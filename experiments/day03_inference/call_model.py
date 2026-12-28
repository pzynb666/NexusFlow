import asyncio
import os
import sys
import time

from getpass import getpass

import httpx

from app.llm.gateway import ModelConfig, ModelGateway


async def benchmark(gateway):

    topics = [
        "虚拟内存",
        "拓扑排序",
        "进程死锁"
    ]

    async def call(topic):

        return await gateway.chat(
            messages=[
                {
                    "role": "user",
                    "content": f"用100字解释{topic}"
                }
            ],
            max_tokens=128
        )

    # 串行执行
    start = time.perf_counter()

    serial_results = []

    for topic in topics:

        result = await call(topic)
        serial_results.append(result)

    serial_time = time.perf_counter() - start

    # 并发执行
    start = time.perf_counter()

    parallel_results = await asyncio.gather(
        *(call(topic) for topic in topics)
    )

    parallel_time = time.perf_counter() - start

    # 输出实验数据
    print("\n===== 性能测试 =====")
    print("串行耗时:", round(serial_time, 3), "秒")
    print("并发耗时:", round(parallel_time, 3), "秒")
    print("加速比:", round(serial_time / parallel_time, 3))

    for name, results, duration in [
        ("串行", serial_results, serial_time),
        ("并发", parallel_results, parallel_time)
    ]:

        tokens = [
            result.completion_tokens
            for result in results
        ]

        if all(token is not None for token in tokens):

            total_tokens = sum(tokens)

            print(name, "总输出Token:", total_tokens)
            print(
                name,
                "吞吐量:",
                round(total_tokens / duration, 2),
                "tokens/s"
            )


async def main():

    config = ModelConfig(
        provider=os.getenv("LLM_PROVIDER", "vllm"),
        base_url=os.getenv(
            "LLM_BASE_URL",
            "http://127.0.0.1:18000/v1"
        ),
        model=os.getenv(
            "LLM_MODEL",
            "nexusflow-qwen"
        ),
        api_key=getpass("请输入模型API Key: ")
    )

    timeout = httpx.Timeout(
        120.0,
        connect=10.0
    )

    async with httpx.AsyncClient(
        timeout=timeout
    ) as client:

        gateway = ModelGateway(config, client)

        result = await gateway.chat([
            {
                "role": "user",
                "content": "详细解释什么是DAG和拓扑排序。"
            }
        ])

        print("\n===== 模型调用结果 =====")
        print("模型:", result.model)
        print("回答:", result.text)
        print("输入Token:", result.prompt_tokens)
        print("输出Token:", result.completion_tokens)
        print("耗时:", result.latency_ms, "ms")

        if "--benchmark" in sys.argv:

            await benchmark(gateway)


if __name__ == "__main__":

    asyncio.run(main())