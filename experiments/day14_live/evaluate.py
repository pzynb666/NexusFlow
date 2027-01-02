import argparse
import json
import statistics
import time

from datetime import datetime
from pathlib import Path

import httpx

from app.evaluation.evaluator import evaluate_result


CASES = [

    {
        "name": "case-a",

        "orders": [10000, 14000],

        "paid_cents": 22000
    },

    {
        "name": "case-b",

        "orders": [5000, 7000, 3000],

        "paid_cents": 15000
    },

    {
        "name": "case-c",

        "orders": [12000, 24000],

        "paid_cents": 35000
    }
]


def run_case(client, case, mode, timeout):

    started = time.perf_counter()

    response = client.post(

        "/api/runs",

        json={

            "goal": "请核对订单支付情况",

            "orders": case["orders"],

            "paid_cents": case["paid_cents"],

            "budget_microyuan": 100000,

            "mode": mode,

            "fault": "none"
        }
    )

    response.raise_for_status()

    run_id = response.json()["run_id"]

    print(

        f"[SUBMIT] {case['name']} {mode} {run_id}"

    )

    deadline = time.monotonic() + timeout

    record = None

    while time.monotonic() < deadline:

        response = client.get(

            f"/api/runs/{run_id}"

        )

        response.raise_for_status()

        record = response.json()

        if record["status"] in {

            "succeeded",

            "failed",

            "interrupted"

        }:

            break

        time.sleep(1)

    else:

        return {

            "case": case["name"],

            "mode": mode,

            "run_id": run_id,

            "status": "timeout",

            "correct": False,

            "elapsed_ms": round(

                (time.perf_counter() - started) * 1000,

                2
            )
        }

    elapsed_ms = (

        time.perf_counter() - started

    ) * 1000

    final = record.get("result") or {}

    evaluation = evaluate_result(

        final,

        case["orders"],

        case["paid_cents"]
    )

    response = client.get(

        f"/api/runs/{run_id}/metrics"

    )

    response.raise_for_status()

    metrics = response.json()

    budget = record.get("budget") or {}

    return {

        "case": case["name"],

        "mode": mode,

        "run_id": run_id,

        "status": record["status"],

        "correct": (

            record["status"] == "succeeded"

            and evaluation["passed"]
        ),

        "elapsed_ms": round(elapsed_ms, 2),

        "model_calls": (

            metrics["model_calls_started"]

        ),

        "known_tokens": metrics["known_tokens"],

        "unknown_usage_calls": (

            metrics["unknown_usage_calls"]

        ),

        "logical_cost_microyuan": (

            budget.get("spent")

        ),

        "evaluation": evaluation
    }


def summarize(rows):

    summary = {}

    for mode in ["mock", "live"]:

        group = [

            row for row in rows

            if row["mode"] == mode
        ]

        if not group:

            continue

        correct = [

            row for row in group

            if row["correct"]
        ]

        summary[mode] = {

            "sample_count": len(group),

            "correct_count": len(correct),

            "accuracy": len(correct) / len(group),

            "median_correct_latency_ms": (

                statistics.median([

                    row["elapsed_ms"]

                    for row in correct
                ])

                if correct

                else None
            ),

            "known_tokens_total": sum(

                row.get("known_tokens", 0)

                for row in group
            ),

            "model_calls_total": sum(

                row.get("model_calls", 0)

                for row in group
            ),

            "timeout_count": sum(

                row["status"] == "timeout"

                for row in group
            )
        }

    return summary


def save_report(path, rows):

    report = {

        "results": rows,

        "summary": summarize(rows)
    }

    path.write_text(

        json.dumps(

            report,

            indent=2,

            ensure_ascii=False
        ),

        encoding="utf-8"
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(

        "--mode",

        choices=["mock", "live", "both"],

        default="mock"
    )

    parser.add_argument(

        "--repeats",

        type=int,

        default=1
    )

    parser.add_argument(

        "--timeout",

        type=int,

        default=900
    )

    args = parser.parse_args()

    if args.repeats <= 0 or args.timeout <= 0:

        parser.error("实验次数和超时必须大于0")

    modes = (

        ["mock", "live"]

        if args.mode == "both"

        else [args.mode]
    )

    directory = (

        Path("_local")

        / "artifacts"

        / "day14"
    )

    directory.mkdir(

        parents=True,

        exist_ok=True
    )

    timestamp = datetime.now().strftime(

        "%Y%m%d-%H%M%S-%f"

    )

    path = directory / f"evaluation-{timestamp}.json"

    rows = []

    with httpx.Client(

        base_url="http://127.0.0.1:8080",

        timeout=30,

        trust_env=False

    ) as client:

        for _ in range(args.repeats):

            for mode in modes:

                for case in CASES:

                    row = run_case(

                        client,

                        case,

                        mode,

                        args.timeout
                    )

                    rows.append(row)

                    save_report(path, rows)

                    print(

                        json.dumps(

                            row,

                            ensure_ascii=False
                        )
                    )

                    if row["status"] == "timeout":

                        print(

                            "[STOP] 任务可能仍在后台运行，"

                            "停止提交后续实验"
                        )

                        print("[SAVED]", path)

                        return

    print("\n===== MODEL EVALUATION =====")

    print(

        json.dumps(

            summarize(rows),

            indent=2,

            ensure_ascii=False
        )
    )

    print("[SAVED]", path)


if __name__ == "__main__":

    main()