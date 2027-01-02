import asyncio
import json
import time

import httpx

from app.evaluation.evaluator import evaluate_result


BASE_URL = "http://127.0.0.1:8080"


async def submit(client, fault="none", budget=100000):

    response = await client.post(

        "/api/runs",

        json={

            "goal": "NexusFlow最终验收",

            "orders": [10000, 14000],

            "paid_cents": 22000,

            "budget_microyuan": budget,

            "mode": "mock",

            "fault": fault
        }
    )

    assert response.status_code == 202, response.text

    assert response.headers.get("X-Request-ID")

    run_id = response.json()["run_id"]

    print("[SUBMIT]", run_id)

    return run_id


async def wait_for_completion(client, run_id):

    deadline = time.monotonic() + 180

    while time.monotonic() < deadline:

        response = await client.get(

            f"/api/runs/{run_id}"

        )

        response.raise_for_status()

        record = response.json()

        if record["status"] in {

            "succeeded",

            "failed",

            "interrupted"

        }:

            return record

        await asyncio.sleep(0.5)

    raise TimeoutError(

        f"工作流尚未完成: {run_id}"

    )


async def verify_graph(client, run_id):

    response = await client.get(

        f"/api/runs/{run_id}/graph"

    )

    response.raise_for_status()

    graph = response.json()

    nodes = graph["nodes"]

    assert len(nodes) == 5

    assert all(

        node["saved"]

        for node in nodes
    )

    node_ids = {

        node["id"]

        for node in nodes
    }

    assert all(

        edge["source"] in node_ids

        and edge["target"] in node_ids

        for edge in graph["edges"]
    )

    print("[PASS] DAG graph")


async def read_sse(client, run_id, after=0):

    ids = []

    terminal_received = False

    async with client.stream(

        "GET",

        f"/api/runs/{run_id}/stream",

        headers={

            "Last-Event-ID": str(after)
        }

    ) as response:

        response.raise_for_status()

        async for line in response.aiter_lines():

            if line.startswith("id:"):

                ids.append(

                    int(line.split(":", 1)[1].strip())

                )

            elif line == "event: end":

                terminal_received = True

    assert terminal_received

    assert all(

        item > after

        for item in ids
    )

    assert ids == sorted(set(ids))

    return ids


async def verify_event_replay(client, run_id):

    original = await read_sse(

        client,

        run_id
    )

    assert len(original) >= 2

    cursor = original[0]

    replay = await read_sse(

        client,

        run_id,

        after=cursor
    )

    assert replay == original[1:]

    print("[PASS] SSE replay and cursor recovery")


async def main():

    async with httpx.AsyncClient(

        base_url=BASE_URL,

        timeout=60,

        trust_env=False

    ) as client:

        # 1. 健康检查

        health = await client.get("/health")

        assert health.status_code == 200

        assert health.headers.get("X-Request-ID")

        print("[PASS] Health and request tracking")

        # 2. 非法请求

        invalid = await client.post(

            "/api/runs",

            json={"budget_microyuan": -1}
        )

        assert invalid.status_code == 422

        print("[PASS] Invalid request rejected")

        # 3. 工作流并发提交

        normal_id, recovery_id = await asyncio.gather(

            submit(client, fault="none"),

            submit(client, fault="fail_once")
        )

        assert normal_id != recovery_id

        normal, recovery = await asyncio.gather(

            wait_for_completion(client, normal_id),

            wait_for_completion(client, recovery_id)
        )

        # 4. 最终结果验证

        for record in [normal, recovery]:

            assert record["status"] == "succeeded"

            assert record["claims"] == 1

            assert record["phase"] == "done"

            evaluation = evaluate_result(

                record["result"],

                [10000, 14000],

                22000
            )

            assert evaluation["passed"]

            assert len(record["saved_tasks"]) == 5

        print("[PASS] Concurrent job submissions")

        print("[PASS] Result correctness")

        # 5. 局部恢复验证

        final = recovery["result"]

        assert final["attempts"] == 2

        assert len(

            final["rounds"][-1]["reused"]

        ) == 3

        print("[PASS] Local recovery")

        # 6. DAG接口验证

        await verify_graph(

            client,

            normal_id
        )

        # 7. SSE断线续读验证

        await verify_event_replay(

            client,

            recovery_id
        )

        # 8. 预算不足时必须拒绝模型调用

        low_budget_id = await submit(

            client,

            budget=1
        )

        low_budget = await wait_for_completion(

            client,

            low_budget_id
        )

        assert low_budget["status"] == "failed"

        assert low_budget["result"]["success"] is False

        low_metrics = await client.get(

            f"/api/runs/{low_budget_id}/metrics"

        )

        low_metrics.raise_for_status()

        assert (

            low_metrics.json()["model_calls_started"] == 0

        )

        print("[PASS] Budget enforcement")

        # 9. 不存在的任务

        missing = await client.get(

            "/api/runs/non-existent-acceptance-id"

        )

        assert missing.status_code == 404

        print("[PASS] Missing run detection")

        # 10. 已完成任务不能恢复

        response = await client.post(

            f"/api/runs/{normal_id}/resume"

        )

        assert response.status_code == 409

        print("[PASS] State transition protection")

        # 11. 系统指标

        response = await client.get(

            "/api/system/summary"

        )

        response.raise_for_status()

        summary = response.json()

        assert summary["statuses"]["succeeded"] >= 2

        print("[PASS] System metrics")

        print(json.dumps(

            summary,

            indent=2,

            ensure_ascii=False
        ))

        print("\n===== ALL ACCEPTANCE TESTS PASSED =====")


if __name__ == "__main__":

    asyncio.run(main())