import asyncio
import time

import httpx

from app.evaluation.evaluator import evaluate_result


BASE_URL = "http://127.0.0.1:8080"


async def test_api(client, fault):

    payload = {

        "goal": "请核对订单支付情况",

        "orders": [10000, 14000],

        "paid_cents": 22000,

        "budget_microyuan": 100000,

        "mode": "mock",

        "fault": fault
    }

    response = await client.post(
        "/api/runs",
        json=payload
    )

    assert response.status_code == 202

    run_id = response.json()["run_id"]

    print("[SUBMITTED]", run_id)

    deadline = time.monotonic() + 120

    while time.monotonic() < deadline:

        response = await client.get(
            f"/api/runs/{run_id}"
        )

        response.raise_for_status()

        record = response.json()

        print(
            "[STATUS]",
            record["status"],
            record["phase"],
            record["saved_tasks"]
        )

        if record["status"] == "succeeded":

            break

        if record["status"] in {
            "failed",
            "interrupted"
        }:

            raise RuntimeError(
                f"工作流执行失败: {record}"
            )

        await asyncio.sleep(0.5)

    else:

        raise TimeoutError(
            "工作流未在规定时间内完成"
        )

    response = await client.get(
        f"/api/runs/{run_id}/result"
    )

    response.raise_for_status()

    final = response.json()

    evaluation = evaluate_result(
        final,

        payload["orders"],

        payload["paid_cents"]
    )

    assert evaluation["passed"]

    if fault == "fail_once":

        assert final["attempts"] == 2

        assert len(
            final["rounds"][-1]["reused"]
        ) == 3

    print("[API TEST PASSED]", fault)


async def main():

    async with httpx.AsyncClient(
        base_url=BASE_URL,
        timeout=30,
        trust_env=False
    ) as client:

        response = await client.get(
            "/health"
        )

        response.raise_for_status()

        await test_api(
            client,
            fault="none"
        )

        await test_api(
            client,
            fault="fail_once"
        )

        print("\nALL API TESTS PASSED")


if __name__ == "__main__":

    asyncio.run(main())