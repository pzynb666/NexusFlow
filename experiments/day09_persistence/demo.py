import argparse
import asyncio
import json
import os

from getpass import getpass

import httpx

from app.persistence.database import (
    build_engine,
    init_database
)

from app.persistence.store import (
    PostgresRunStore
)

from app.persistence.budget import (
    PersistentBudgetManager
)

from app.routing.router import (
    ModelRouter,
    ModelProfile
)

from app.llm.gateway import (
    ModelConfig,
    ModelGateway
)

from app.multi_agent.agents import WorkerAgent

from experiments.day08_recovery.demo import (
    initial_state,
    build_mock_models,
    execute_case
)


class CrashWorker(WorkerAgent):

    async def reconcile(
        self,
        orders,
        paid_cents
    ):

        print(
            "\n[CRASH] 模拟Python进程突然退出",
            flush=True
        )

        # 仅用于本地模拟实验
        # 直接结束当前实验的Python进程

        os._exit(86)


def build_live_models(client):

    api_key = (
        os.getenv("VLLM_API_KEY")

        or getpass("vLLM API Key: ")
    )

    config = ModelConfig(

        provider="vllm",

        base_url=os.getenv(
            "VLLM_BASE_URL",
            "http://127.0.0.1:18000/v1"
        ),

        model=os.getenv(
            "VLLM_MODEL",
            "nexusflow-qwen"
        ),

        api_key=api_key
    )

    gateway = ModelGateway(
        config,
        client
    )

    return [
        ModelProfile(

            name="self-hosted-qwen",

            gateway=gateway,

            capability=2,

            # GPU租赁成本需要独立计算

            input_price=0,

            output_price=0,

            input_cap=4096,

            supports_tools=True,

            supports_structured=True
        )
    ]


async def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "action",
        choices=[
            "start",
            "resume",
            "status"
        ]
    )

    parser.add_argument("run_id")

    parser.add_argument(
        "--crash",
        action="store_true"
    )

    parser.add_argument(
        "--live",
        action="store_true"
    )

    args = parser.parse_args()

    if len(args.run_id) > 80:

        parser.error(
            "run_id长度不能超过80字符"
        )

    if (
        args.action != "start"

        and (args.crash or args.live)
    ):

        parser.error(
            "--crash和--live仅用于start"
        )

    if args.crash and args.live:

        parser.error(
            "强制退出实验请使用Mock模型"
        )

    engine = build_engine()

    try:

        await init_database(engine)

        store = PostgresRunStore(
            engine,
            args.run_id
        )

        if args.action == "status":

            row = await store.load_run()

            if row is None:

                raise RuntimeError(
                    "工作流不存在"
                )

            receipts = await store.load_receipts()

            budget = await PersistentBudgetManager.open(
                engine,
                args.run_id
            )

            print(json.dumps(
                {
                    "run_id": args.run_id,

                    "backend": row["backend"],

                    "phase": row["phase"],

                    "revision": row["revision"],

                    "saved_tasks": sorted(receipts),

                    "budget": budget.snapshot()
                },
                ensure_ascii=False,
                indent=2
            ))

            return

        async with store.lock():

            row = await store.load_run()

            if args.action == "start":

                if row is not None:

                    raise RuntimeError(
                        "run_id已存在，请使用resume"
                    )

                backend = (
                    "live" if args.live else "mock"
                )

                state = initial_state()

                await store.create_run(

                    state,

                    backend=backend,

                    budget_limit=100000
                )

            else:

                if row is None:

                    raise RuntimeError(
                        "不存在该工作流"
                    )

                backend = row["backend"]

                state = row["state"]

                if state["phase"] == "done":

                    print(
                        "工作流已经执行结束"
                    )

                    print(
                        state.get("final")
                    )

                    return

                print(
                    "[RESUME] phase:",
                    state["phase"]
                )

            budget = await PersistentBudgetManager.open(

                engine,

                args.run_id
            )

            print(
                "[BUDGET]",
                budget.snapshot()
            )

            if budget.reserved:

                print(
                    "[WARNING] 存在未结算的预算预留"
                )

            async with httpx.AsyncClient(

                timeout=120,

                trust_env=False

            ) as client:

                models = (
                    build_live_models(client)

                    if backend == "live"

                    else build_mock_models()
                )

                router = ModelRouter(

                    models,

                    budget,

                    mode="adaptive"
                )

                result = await execute_case(

                    router,

                    reuse_results=True,

                    worker_class=(
                        CrashWorker
                        if args.crash
                        else WorkerAgent
                    ),

                    store=store,

                    state=state
                )

                print("\n===== FINAL RESULT =====")

                print(json.dumps(

                    result["final"],

                    ensure_ascii=False,

                    indent=2
                ))

                print("\n===== PERSISTENT BUDGET =====")

                print(
                    await budget.refresh()
                )

                if not result["final"]["success"]:

                    raise RuntimeError(
                        "任务执行结束但业务验收未通过"
                    )

    finally:

        await engine.dispose()


if __name__ == "__main__":

    asyncio.run(main())