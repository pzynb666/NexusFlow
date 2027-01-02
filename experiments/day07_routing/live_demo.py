import asyncio
import os

from getpass import getpass

import httpx

from app.llm.gateway import (
    ModelConfig,
    ModelGateway
)

from app.routing.router import ModelProfile

from experiments.day08_recovery.demo import run_case


async def main():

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

    async with httpx.AsyncClient(
        timeout=120,
        trust_env=False
    ) as client:

        gateway = ModelGateway(
            config,
            client
        )

        models = [
            ModelProfile(
                name="self-hosted-qwen",
                gateway=gateway,
                capability=2,

                # 第三方API费用为零
                # GPU租赁费用另外统计

                input_price=0,
                output_price=0,
                input_cap=4096,

                supports_tools=True,
                supports_structured=True
            )
        ]

        metrics = await run_case(
            mode="adaptive",
            reuse_results=True,
            fail_once=True,
            models=models
        )

        if not metrics["success"]:

            raise RuntimeError(
                "真实模型联调未通过，请检查日志"
            )

        print("\nLIVE GPU TEST PASSED")


if __name__ == "__main__":

    asyncio.run(main())