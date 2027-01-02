import asyncio
import json

from app.agent.runtime import AgentRuntime
from app.agent.tools import build_local_registry
from app.agent.skills import build_skill_registry

from app.agent.mcp_adapter import (
    connect_accounting_mcp,
    register_mcp_tools
)

from app.multi_agent.agents import (
    WorkerAgent,
    evidence_valid
)

from experiments.day06_multi_agent.demo import (
    MockGateway
)


async def main():

    tools = build_local_registry()

    skills = build_skill_registry()

    async with connect_accounting_mcp() as mcp:

        await register_mcp_tools(tools, mcp)

        runtime = AgentRuntime(
            MockGateway(),
            tools,
            skills
        )

        worker = WorkerAgent(runtime)

        report = await worker.reconcile(
            [10000, 14000],
            22000
        )

        print("\n===== RAW REPORT =====")

        print(json.dumps(
            report,
            ensure_ascii=False,
            indent=2
        ))

        print("\n===== EVIDENCE VALID =====")

        print(
            evidence_valid(
                report,
                [10000, 14000],
                22000
            )
        )


if __name__ == "__main__":

    asyncio.run(main())