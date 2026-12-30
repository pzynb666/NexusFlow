import asyncio
import json

from app.routing.budget import BudgetManager

from app.routing.router import (
    ModelRouter,
    ModelProfile
)

from app.agent.tools import (
    build_local_registry
)

from app.agent.skills import (
    build_skill_registry
)

from app.agent.mcp_adapter import (
    connect_accounting_mcp,
    register_mcp_tools
)

from experiments.day06_multi_agent.demo import (
    MockGateway,
    run_system
)


class SlowMockGateway(MockGateway):

    async def chat(self, messages, **kwargs):

        await asyncio.sleep(0.1)

        return await super().chat(
            messages,
            **kwargs
        )


async def experiment(mode):

    budget = BudgetManager(
        limit=100000
    )

    # 以下模型名称、价格、能力均为实验假设

    models = [
        ModelProfile(
            name="mock-medium",
            gateway=MockGateway(),
            capability=2,
            input_price=0.5,
            output_price=1.0,
            input_cap=4096,
            latency_ema=1.0,
            quality_ema=0.7
        ),
        ModelProfile(
            name="mock-strong",
            gateway=SlowMockGateway(),
            capability=3,
            input_price=2.0,
            output_price=8.0,
            input_cap=4096,
            latency_ema=2.0,
            quality_ema=0.9
        )
    ]

    router = ModelRouter(
        models,
        budget,
        mode=mode
    )

    tools = build_local_registry()
    skills = build_skill_registry()

    async with connect_accounting_mcp() as mcp:

        await register_mcp_tools(tools, mcp)

        gateways = {
            role: router.for_role(role)
            for role in [
                "planner",
                "researcher",
                "worker",
                "verifier"
            ]
        }

        for trial in range(2):

            offset = len(router.history)

            result = await run_system(
                gateways,
                tools,
                skills
            )

            current_history = router.history[
                offset:
            ]

            worker_models = {
                item["model"]
                for item in current_history
                if item["role"] == "worker"
            }

            # 单一Worker模型、没有重新规划时，
            # 才将本次任务验收结果粗略归因给该模型
            if (
                len(worker_models) == 1
                and result["final"]["attempts"] == 1
            ):

                router.feedback(
                    next(iter(worker_models)),
                    result["final"]["success"]
                )

            print("第", trial + 1, "轮完成")

    print("\n===== 模型路由记录 =====")

    print(json.dumps(
        router.history,
        ensure_ascii=False,
        indent=2
    ))

    print("\n===== 预算状态 =====")

    print(budget.snapshot())

    print("实际结算成本（元）:",
          budget.spent / 1000000)

    print("\n===== 更新后的模型状态 =====")

    for model in models:

        print(
            model.name,
            "latency_ema:", model.latency_ema,
            "quality_ema:", model.quality_ema
        )


async def main():

    for mode in [
        "cheapest",
        "strongest",
        "adaptive"
    ]:

        print(
            "\n===== 策略：",
            mode,
            "====="
        )

        await experiment(mode)


if __name__ == "__main__":

    asyncio.run(main())