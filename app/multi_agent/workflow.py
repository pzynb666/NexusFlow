from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from app.core.scheduler import (
    DAGScheduler,
    TaskOutcome,
    TaskStatus
)

from app.multi_agent.contracts import (
    TaskPlan,
    validate_plan
)


class WorkflowState(TypedDict, total=False):

    request: str
    orders: list[int]
    paid_cents: int

    plan: dict
    attempts: int
    report: dict
    task_states: dict

    passed: bool
    feedback: str
    error: str
    final: dict


def build_workflow(
    planner,
    researcher,
    worker,
    verifier
):

    async def plan_node(state):

        attempts = state.get("attempts", 0) + 1

        try:

            plan = await planner.plan(
                state["request"],
                state.get("feedback", "")
            )

            return {
                "plan": plan.model_dump(),
                "attempts": attempts,
                "error": "",
                "passed": False,
                "report": {}
            }

        except Exception as exc:

            return {
                "attempts": attempts,
                "error": str(exc),
                "feedback": str(exc),
                "passed": False
            }

    def after_plan(state):

        if not state.get("error"):

            return "execute"

        if state["attempts"] < 2:

            return "plan"

        return "finish"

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

        async def executor(node, inputs):

            action = action_by_id[node.task_id]

            data = {
                action_by_id[key]: value
                for key, value in inputs.items()
            }

            match action:

                case "read_orders":

                    return TaskOutcome(
                        state["orders"]
                    )

                case "read_payments":

                    return TaskOutcome(
                        state["paid_cents"]
                    )

                case "research_rules":

                    return TaskOutcome(
                        await researcher.research()
                    )

                case "reconcile":

                    return TaskOutcome(
                        await worker.reconcile(
                            data["read_orders"],
                            data["read_payments"]
                        )
                    )

                case "report":

                    return TaskOutcome(
                        data["reconcile"]
                    )

            raise ValueError("未知任务")

        scheduler = DAGScheduler(
            graph,
            max_workers=3,
            task_timeout=600
        )

        result = await scheduler.run(
            executor
        )

        success = (
            result.states.get(report_id)
            == TaskStatus.SUCCESS
        )

        return {
            "task_states": {
                key: value.value
                for key, value in result.states.items()
            },
            "report": (
                result.results[report_id]
                if success else {}
            ),
            "error": (
                "" if success
                else str(result.errors)
            )
        }

    async def verify_node(state):

        if state.get("error"):

            return {
                "passed": False,
                "feedback": state["error"]
            }

        try:

            review = await verifier.verify(
                state["report"],
                state["orders"],
                state["paid_cents"]
            )

            return {
                "passed": review.passed,
                "feedback": review.reason
            }

        except Exception as exc:

            return {
                "passed": False,
                "feedback": str(exc)
            }

    def after_verify(state):

        if state.get("passed"):

            return "finish"

        if state.get("attempts", 0) >= 2:

            return "finish"

        return "plan"

    def finish_node(state):

        passed = state.get("passed", False)

        return {
            "final": {
                "success": passed,
                "attempts": state.get("attempts", 0),
                "report": (
                    state.get("report")
                    if passed else None
                ),
                "feedback": state.get("feedback", "")
            }
        }

    builder = StateGraph(WorkflowState)

    builder.add_node("plan", plan_node)
    builder.add_node("execute", execute_node)
    builder.add_node("verify", verify_node)
    builder.add_node("finish", finish_node)

    builder.add_edge(START, "plan")

    builder.add_conditional_edges(
        "plan",
        after_plan,
        {
            "plan": "plan",
            "execute": "execute",
            "finish": "finish"
        }
    )

    builder.add_edge("execute", "verify")

    builder.add_conditional_edges(
        "verify",
        after_verify,
        {
            "plan": "plan",
            "finish": "finish"
        }
    )

    builder.add_edge("finish", END)

    return builder.compile()