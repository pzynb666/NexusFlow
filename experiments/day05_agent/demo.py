import asyncio
import json
import sys

from getpass import getpass

from types import SimpleNamespace

import httpx

from app.agent.tools import build_local_registry

from app.agent.skills import build_skill_registry

from app.agent.runtime import AgentRuntime

from app.agent.mcp_adapter import (
    connect_accounting_mcp,
    register_mcp_tools
)

from app.core.scheduler import (
    DAGScheduler,
    TaskOutcome
)

from app.llm.gateway import (
    ModelConfig,
    ModelGateway
)

from experiments.day04_scheduler.demo import (
    build_graph,
    simulated_executor
)


class FakeGateway:

    async def chat(self, messages, **kwargs):

        user_data = json.loads(
            next(
                message["content"]
                for message in messages
                if message["role"] == "user"
            )
        )

        observations = [
            json.loads(message["content"])
            for message in messages
            if message["role"] == "tool"
        ]

        if not observations:

            name = "sum_cents"

            arguments = {
                "values": user_data["orders"]
            }

            call_id = "sum_001"

        elif len(observations) == 1:

            expected = observations[0]["result"][
                "total_cents"
            ]

            name = "mcp_difference"

            arguments = {
                "expected_cents": expected,
                "paid_cents": user_data["paid_cents"]
            }

            call_id = "difference_001"

        else:

            return SimpleNamespace(
                text=json.dumps(
                    observations[-1]["result"],
                    ensure_ascii=False
                ),
                finish_reason="stop",
                tool_calls=[]
            )

        return SimpleNamespace(
            text="",
            finish_reason="tool_calls",
            tool_calls=[{
                "id": call_id,
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": json.dumps(
                        arguments
                    )
                }
            }]
        )


async def execute_workflow(runtime):

    async def executor(node, inputs):

        if node.task_id == "reconcile":

            data = inputs["inspect"]

            agent_result = await runtime.run(
                query=json.dumps(
                    data,
                    ensure_ascii=False
                ),
                skill_name="reconciliation"
            )

            successful_tools = {
                event["tool"]
                for event in agent_result.events
                if event["status"] == "success"
            }

            required = {
                "sum_cents",
                "mcp_difference"
            }

            if not required.issubset(successful_tools):

                raise RuntimeError(
                    "Agent未成功完成必要工具调用"
                )

            return TaskOutcome({
                "answer": agent_result.text,
                "steps": agent_result.steps,
                "events": agent_result.events
            })

        return await simulated_executor(
            node,
            inputs
        )

    graph = build_graph()

    scheduler = DAGScheduler(
        graph,
        max_workers=3,
        task_timeout=600
    )

    report = await scheduler.run(
        executor
    )

    print("\n===== 执行状态 =====")

    for task_id, status in report.states.items():

        print(task_id, status.value)

    print("\n===== 最终交付 =====")

    print(
        json.dumps(
            report.results.get("report"),
            ensure_ascii=False,
            indent=2
        )
    )

    print("\n错误:", report.errors)


async def main():

    registry = build_local_registry()

    skills = build_skill_registry()

    print("可用技能:", skills.catalog())

    async with connect_accounting_mcp() as mcp_client:

        await register_mcp_tools(
            registry,
            mcp_client
        )

        if "--live" not in sys.argv:

            runtime = AgentRuntime(
                FakeGateway(),
                registry,
                skills
            )

            await execute_workflow(
                runtime
            )

            return

        config = ModelConfig(
            provider="vllm",
            base_url="http://127.0.0.1:18000/v1",
            model="nexusflow-qwen",
            api_key=getpass("模型API Key: ")
        )

        async with httpx.AsyncClient(
            timeout=120,
            trust_env=False
        ) as client:

            gateway = ModelGateway(
                config,
                client
            )

            runtime = AgentRuntime(
                gateway,
                registry,
                skills
            )

            await execute_workflow(
                runtime
            )


if __name__ == "__main__":

    asyncio.run(main())