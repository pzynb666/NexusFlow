import asyncio
import json
import time

from app.agent.runtime import AgentRuntime

from app.agent.tools import build_local_registry

from app.agent.skills import build_skill_registry

from app.agent.mcp_adapter import (
    connect_accounting_mcp,
    register_mcp_tools
)

from app.multi_agent.agents import (
    PlannerAgent,
    ResearcherAgent,
    WorkerAgent,
    VerifierAgent
)

from app.multi_agent.workflow import build_workflow

from app.routing.budget import BudgetManager

from app.routing.router import (
    ModelRouter,
    ModelProfile
)

from experiments.day06_multi_agent.demo import (
    MockGateway
)


def initial_state():

    return {
        "request": "请核对订单支付情况",
        "orders": [10000, 14000],
        "paid_cents": 22000,
        "attempts": 0,
        "phase": "plan",
        "receipts": {},
        "rounds": []
    }


def build_mock_models():

    return [
        ModelProfile(
            name="mock-medium",
            gateway=MockGateway(),
            capability=2,
            input_price=0.5,
            output_price=1.0,
            input_cap=4096
        )
    ]


class FaultInjectionWorker(WorkerAgent):

    def __init__(self, runtime):

        super().__init__(runtime)

        self.calls = 0

    async def reconcile(
        self,
        orders,
        paid_cents
    ):

        self.calls += 1

        if self.calls == 1:

            print(
                "[FAULT] 模拟Worker执行失败"
            )

            raise RuntimeError(
                "模拟临时故障"
            )

        return await super().reconcile(
            orders,
            paid_cents
        )


async def execute_case(
    router,
    reuse_results=True,
    worker_class=WorkerAgent,
    store=None,
    state=None
):

    tools = build_local_registry()

    skills = build_skill_registry()

    async with connect_accounting_mcp() as mcp:

        await register_mcp_tools(
            tools,
            mcp
        )

        runtime = AgentRuntime(
            router.for_role("worker"),
            tools,
            skills
        )

        workflow = build_workflow(

            planner=PlannerAgent(
                router.for_role("planner")
            ),

            researcher=ResearcherAgent(
                router.for_role("researcher")
            ),

            worker=worker_class(runtime),

            verifier=VerifierAgent(
                router.for_role("verifier")
            ),

            reuse_results=reuse_results,

            store=store
        )

        return await workflow.ainvoke(
            state if state is not None
            else initial_state(),

            config={
                "recursion_limit": 30
            }
        )


async def run_case(
    mode,
    reuse_results,
    fail_once,
    models=None
):

    budget = BudgetManager(100000)

    router = ModelRouter(
        models if models is not None
        else build_mock_models(),

        budget,
        mode=mode
    )

    start = time.perf_counter()

    result = await execute_case(

        router,

        reuse_results=reuse_results,

        worker_class=(
            FaultInjectionWorker
            if fail_once else WorkerAgent
        )
    )

    metrics = {
        "success": result["final"]["success"],

        "actual_task_executions": sum(
            len(item["executed"])

            for item in result.get("rounds", [])
        ),

        "reused_tasks": sum(
            len(item["reused"])

            for item in result.get("rounds", [])
        ),

        "model_calls": len(router.history),

        "cost_microyuan": budget.spent,

        "elapsed_seconds": round(
            time.perf_counter() - start,
            4
        )
    }

    print(json.dumps(
        result["final"],
        ensure_ascii=False,
        indent=2
    ))

    print("\nMETRICS:")

    print(json.dumps(
        metrics,
        ensure_ascii=False,
        indent=2
    ))

    return metrics


async def main():

    print("\n===== FULL RETRY =====")

    full = await run_case(
        mode="adaptive",
        reuse_results=False,
        fail_once=True
    )

    print("\n===== LOCAL RECOVERY =====")

    local = await run_case(
        mode="adaptive",
        reuse_results=True,
        fail_once=True
    )

    assert full["success"]

    assert local["success"]

    assert local["reused_tasks"] == 3

    assert (
        local["actual_task_executions"]
        < full["actual_task_executions"]
    )

    assert (
        local["model_calls"]
        < full["model_calls"]
    )

    print("\nDAY 8 TEST PASSED")


if __name__ == "__main__":

    asyncio.run(main())