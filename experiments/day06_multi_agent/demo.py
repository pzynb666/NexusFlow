import asyncio
import json

from types import SimpleNamespace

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

from experiments.day05_agent.demo import FakeGateway


SAMPLE_PLAN = {
    "tasks": [
        {
            "task_id": "T1",
            "action": "read_orders",
            "depends_on": []
        },
        {
            "task_id": "T2",
            "action": "read_payments",
            "depends_on": []
        },
        {
            "task_id": "T3",
            "action": "research_rules",
            "depends_on": []
        },
        {
            "task_id": "T4",
            "action": "reconcile",
            "depends_on": ["T1", "T2", "T3"]
        },
        {
            "task_id": "T5",
            "action": "report",
            "depends_on": ["T4"]
        }
    ]
}


class MockGateway:

    def __init__(self):

        self.worker = FakeGateway()

    async def chat(self, messages, **kwargs):

        system = messages[0]["content"]

        if "任务规划智能体" in system:

            text = json.dumps(SAMPLE_PLAN)

        elif "业务规则分析智能体" in system:

            text = "差额为0时表示金额一致。"

        elif "任务验收智能体" in system:

            text = json.dumps({
                "passed": True,
                "reason": "模拟验收通过"
            })

        else:

            result = await self.worker.chat(
                messages,
                **kwargs
            )

            result.prompt_tokens = 150
            result.completion_tokens = 40

            return result

        return SimpleNamespace(
            text=text,
            tool_calls=[],
            finish_reason="stop",
            prompt_tokens=150,
            completion_tokens=40
        )


async def run_system(gateways, tools, skills):

    runtime = AgentRuntime(
        gateways["worker"],
        tools,
        skills
    )

    workflow = build_workflow(
        planner=PlannerAgent(
            gateways["planner"]
        ),
        researcher=ResearcherAgent(
            gateways["researcher"]
        ),
        worker=WorkerAgent(runtime),
        verifier=VerifierAgent(
            gateways["verifier"]
        )
    )

    result = await workflow.ainvoke(
        {
            "request": "请核对订单支付情况",
            "orders": [10000, 14000],
            "paid_cents": 22000,
            "attempts": 0
        },
        config={"recursion_limit": 20}
    )

    print(json.dumps(
        result["final"],
        ensure_ascii=False,
        indent=2
    ))

    return result


async def main():

    tools = build_local_registry()

    skills = build_skill_registry()

    async with connect_accounting_mcp() as mcp:

        await register_mcp_tools(tools, mcp)

        gateways = {
            role: MockGateway()
            for role in [
                "planner",
                "researcher",
                "worker",
                "verifier"
            ]
        }

        await run_system(
            gateways,
            tools,
            skills
        )


if __name__ == "__main__":

    asyncio.run(main())