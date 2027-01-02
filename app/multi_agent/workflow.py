from typing import TypedDict

from langgraph.graph import (
    StateGraph,
    START,
    END
)

from app.core.scheduler import (
    DAGScheduler,
    TaskOutcome,
    TaskStatus
)

from app.multi_agent.contracts import (
    TaskPlan,
    validate_plan
)

from app.multi_agent.agents import (
    evidence_valid
)

from app.routing.budget import BudgetExceeded

from app.recovery.recovery_engine import RecoveryEngine


class WorkflowState(TypedDict, total=False):

    request: str
    orders: list[int]
    paid_cents: int

    phase: str
    plan: dict
    attempts: int

    report: dict
    task_states: dict

    receipts: dict
    rounds: list[dict]

    passed: bool
    feedback: str
    error: str
    budget_exhausted: bool

    final: dict


ACTION_VERSION = {
    "read_orders": "1",
    "read_payments": "1",
    "research_rules": "1",
    "reconcile": "1",
    "report": "1"
}


def build_workflow(
    planner,
    researcher,
    worker,
    verifier,
    reuse_results=True,
    store=None
):

    if store is not None and not reuse_results:

        raise ValueError(
            "持久化模式必须启用结果复用"
        )

    # ==================================================
    # 保存工作流状态，确定下一阶段
    # ==================================================

    async def advance(
        state,
        updates,
        phase,
        invalid_ids=()
    ):

        changes = {
            **updates,
            "phase": phase
        }

        if store is not None:

            merged = {
                **state,
                **changes
            }

            await store.checkpoint(
                merged,
                invalid_ids=invalid_ids
            )

        return changes

    # ==================================================
    # 1. Planner
    # ==================================================

    async def plan_node(state):

        attempts = state.get(
            "attempts", 0
        ) + 1

        try:

            plan = await planner.plan(
                state["request"],
                state.get("feedback", "")
            )

        except Exception as exc:

            exhausted = isinstance(
                exc, BudgetExceeded
            )

            phase = (
                "finish"
                if attempts >= 2 or exhausted
                else "plan"
            )

            return await advance(
                state,
                {
                    "attempts": attempts,
                    "error": str(exc),
                    "feedback": str(exc),
                    "passed": False,
                    "budget_exhausted": exhausted
                },
                phase
            )

        return await advance(
            state,
            {
                "plan": plan.model_dump(),
                "attempts": attempts,
                "error": "",
                "passed": False,
                "budget_exhausted": False,
                "report": {}
            },
            "execute"
        )

    # ==================================================
    # 2. DAG Scheduler与局部恢复
    # ==================================================

    async def execute_node(state):

        plan = TaskPlan.model_validate(
            state["plan"]
        )

        graph = validate_plan(plan)

        action_by_id = {
            task.task_id: task.action

            for task in plan.tasks
        }

        report_id = next(
            task.task_id

            for task in plan.tasks

            if task.action == "report"
        )

        if store is not None:

            receipts = await store.load_receipts()

        elif reuse_results:

            receipts = state.get("receipts", {})

        else:

            receipts = {}

        recovery = RecoveryEngine(
            graph,
            receipts
        )

        reused = []
        executed = []

        async def business_executor(
            action,
            data
        ):

            if action == "read_orders":

                return state["orders"]

            if action == "read_payments":

                return state["paid_cents"]

            if action == "research_rules":

                return await researcher.research()

            if action == "reconcile":

                output = await worker.reconcile(
                    data["read_orders"],
                    data["read_payments"]
                )

                if not evidence_valid(
                    output,
                    data["read_orders"],
                    data["read_payments"]
                ):

                    raise ValueError(
                        "执行证据不正确"
                    )

                return output

            if action == "report":

                return data["reconcile"]

            raise ValueError(
                f"未知业务动作: {action}"
            )

        async def executor(node, inputs):

            task_id = node.task_id

            action = action_by_id[task_id]

            data = {
                action_by_id[key]: value

                for key, value in inputs.items()
            }

            source = {
                "request": state["request"]
            }

            if action == "read_orders":

                source["orders"] = state["orders"]

            if action == "read_payments":

                source["paid_cents"] = (
                    state["paid_cents"]
                )

            fingerprint = {
                "action": action,
                "version": ACTION_VERSION[action],
                "dependencies": inputs,
                "source": source
            }

            if reuse_results:

                hit, output = recovery.lookup(
                    task_id,
                    action,
                    fingerprint
                )

                if hit:

                    reused.append(task_id)

                    print(
                        f"[REUSED] {task_id} ({action})"
                    )

                    return TaskOutcome(output)

            executed.append(task_id)

            print(
                f"[EXECUTING] {task_id} ({action})"
            )

            output = await business_executor(
                action,
                data
            )

            receipt = recovery.save(
                task_id,
                action,
                fingerprint,
                output
            )

            if store is not None:

                # 必须等数据库提交成功后
                # 才向Scheduler返回完成结果

                await store.put_receipt(receipt)

            return TaskOutcome(output)

        scheduler = DAGScheduler(
            graph,
            max_workers=3,
            task_timeout=600
        )

        result = await scheduler.run(executor)

        failed_ids = {
            task_id

            for task_id, status in result.states.items()

            if status == TaskStatus.FAILED
        }

        invalidated = recovery.invalidate(
            failed_ids
        )

        success = (
            result.states.get(report_id)
            == TaskStatus.SUCCESS
        )

        states = {
            key: value.value

            for key, value in result.states.items()
        }

        record = {
            "attempt": state["attempts"],
            "executed": sorted(executed),
            "reused": sorted(reused),
            "failed": sorted(failed_ids),
            "invalidated": sorted(invalidated),
            "states": states
        }

        budget_exhausted = any(
            "BudgetExceeded:" in str(error)

            for error in result.errors.values()
        )

        return await advance(
            state,
            {
                "task_states": states,

                "receipts": recovery.snapshot(),

                "rounds": state.get(
                    "rounds", []
                ) + [record],

                "report": (
                    result.results[report_id]
                    if success else {}
                ),

                "error": (
                    "" if success
                    else str(result.errors)
                ),

                "budget_exhausted": budget_exhausted
            },
            "verify",
            invalid_ids=invalidated
        )

    # ==================================================
    # 3. Verifier
    # ==================================================

    async def verify_node(state):

        updates = {

            "passed": False,

            "feedback": state.get(
                "error", ""
            )
        }

        invalidated = set()

        if not state.get("error"):

            try:

                review = await verifier.verify(
                    state["report"],
                    state["orders"],
                    state["paid_cents"]
                )

                updates["passed"] = review.passed

                updates["feedback"] = review.reason

            except Exception as exc:

                updates["feedback"] = str(exc)

                updates["budget_exhausted"] = (
                    isinstance(exc, BudgetExceeded)
                )

            else:

                if not review.passed:

                    plan = TaskPlan.model_validate(
                        state["plan"]
                    )

                    graph = validate_plan(plan)

                    worker_id = next(
                        task.task_id

                        for task in plan.tasks

                        if task.action == "reconcile"
                    )

                    receipts = (
                        await store.load_receipts()
                        if store is not None
                        else state.get("receipts", {})
                    )

                    recovery = RecoveryEngine(
                        graph,
                        receipts
                    )

                    invalidated = recovery.invalidate(
                        {worker_id}
                    )

                    updates["receipts"] = (
                        recovery.snapshot()
                    )

        exhausted = updates.get(
            "budget_exhausted",
            state.get("budget_exhausted", False)
        )

        phase = (
            "finish"

            if (
                updates["passed"]
                or exhausted
                or state.get("attempts", 0) >= 2
            )

            else "recover"
        )

        return await advance(
            state,
            updates,
            phase,
            invalid_ids=invalidated
        )

    # ==================================================
    # 4. Local Recovery
    # ==================================================

    async def recover_node(state):

        print("\n[RECOVERY] 开始局部恢复")

        return await advance(
            state,
            {
                "attempts": state["attempts"] + 1,
                "error": "",
                "passed": False,
                "report": {},

                "receipts": (
                    state.get("receipts", {})
                    if reuse_results else {}
                )
            },
            "execute"
        )

    # ==================================================
    # 5. Finish
    # ==================================================

    async def finish_node(state):

        passed = state.get("passed", False)

        return await advance(
            state,
            {
                "final": {
                    "success": passed,

                    "attempts": state.get(
                        "attempts", 0
                    ),

                    "report": (
                        state.get("report")
                        if passed else None
                    ),

                    "feedback": state.get(
                        "feedback", ""
                    ),

                    "rounds": state.get(
                        "rounds", []
                    )
                }
            },
            "done"
        )

    # ==================================================
    # 6. LangGraph状态机
    # ==================================================

    builder = StateGraph(WorkflowState)

    builder.add_node("plan", plan_node)

    builder.add_node("execute", execute_node)

    builder.add_node("verify", verify_node)

    builder.add_node("recover", recover_node)

    builder.add_node("finish", finish_node)

    builder.add_conditional_edges(
        START,
        lambda state: state.get("phase", "plan"),
        {
            "plan": "plan",
            "execute": "execute",
            "verify": "verify",
            "recover": "recover",
            "finish": "finish",
            "done": END
        }
    )

    builder.add_conditional_edges(
        "plan",
        lambda state: state["phase"],
        {
            "plan": "plan",
            "execute": "execute",
            "finish": "finish"
        }
    )

    builder.add_edge("execute", "verify")

    builder.add_conditional_edges(
        "verify",
        lambda state: state["phase"],
        {
            "finish": "finish",
            "recover": "recover"
        }
    )

    builder.add_edge("recover", "execute")

    builder.add_edge("finish", END)

    return builder.compile()