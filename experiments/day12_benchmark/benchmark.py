import argparse
import asyncio
import csv
import json
import math
import statistics
import time

from pathlib import Path

from app.routing.budget import BudgetManager
from app.routing.router import ModelRouter

from app.multi_agent.agents import WorkerAgent

from app.evaluation.evaluator import evaluate_result

from experiments.day08_recovery.demo import (
    initial_state,
    build_mock_models,
    execute_case,
    FaultInjectionWorker
)


def percentile(values, p):

    if not values:
        raise ValueError("没有可统计的数据")

    if not 0 < p <= 1:
        raise ValueError("百分位数必须在0到1之间")

    ordered = sorted(values)

    index = math.ceil(
        p * len(ordered)
    ) - 1

    return ordered[index]


async def run_trial(
    strategy,
    trial_id,
    state=None,
    fail_once=True
):

    if strategy not in {"full", "local"}:
        raise ValueError("未知实验策略")

    state = (
        state
        if state is not None
        else initial_state()
    )

    budget = BudgetManager(100000)

    router = ModelRouter(
        build_mock_models(),

        budget,

        mode="adaptive"
    )

    started = time.perf_counter()

    result = await execute_case(

        router,

        reuse_results=(strategy == "local"),

        worker_class=(
            FaultInjectionWorker
            if fail_once else WorkerAgent
        ),

        state=state
    )

    elapsed_ms = (
        time.perf_counter() - started
    ) * 1000

    final = result["final"]

    rounds = final.get("rounds", [])

    evaluation = evaluate_result(
        final,

        state["orders"],

        state["paid_cents"]
    )

    return {
        "trial_id": trial_id,

        "strategy": strategy,

        "success": final["success"],

        "correct": evaluation["passed"],

        "task_executions": sum(
            len(item["executed"])
            for item in rounds
        ),

        "reused_tasks": sum(
            len(item["reused"])
            for item in rounds
        ),

        "model_calls": len(router.history),

        "cost_microyuan": budget.spent,

        "elapsed_ms": round(elapsed_ms, 3)
    }


def summarize(rows):

    output = {}

    for strategy in ["full", "local"]:

        group = [
            row for row in rows
            if row["strategy"] == strategy
        ]

        valid = [
            row for row in group
            if row["success"] and row["correct"]
        ]

        summary = {
            "trials": len(group),

            "success_rate": (
                sum(
                    row["success"]
                    for row in group
                ) / len(group)
            ),

            "correct_rate": (
                sum(
                    row["correct"]
                    for row in group
                ) / len(group)
            ),

            "valid_trials": len(valid)
        }

        if valid:

            durations = [
                row["elapsed_ms"]
                for row in valid
            ]

            summary.update({

                "mean_ms": statistics.mean(
                    durations
                ),

                "p50_ms": statistics.median(
                    durations
                ),

                "p95_ms": percentile(
                    durations, 0.95
                ),

                "mean_task_executions": (
                    statistics.mean(
                        row["task_executions"]
                        for row in valid
                    )
                ),

                "mean_model_calls": (
                    statistics.mean(
                        row["model_calls"]
                        for row in valid
                    )
                ),

                "mean_cost_microyuan": (
                    statistics.mean(
                        row["cost_microyuan"]
                        for row in valid
                    )
                )
            })

        output[strategy] = summary

    # 只对两种策略同时正确成功的配对实验
    # 计算执行次数、模型调用和成本的变化

    pairs = {}

    for row in rows:

        if row["success"] and row["correct"]:

            pairs.setdefault(
                row["trial_id"],
                {}
            )[row["strategy"]] = row

    comparison = {}

    matched_pairs = [
        pair for pair in pairs.values()
        if "full" in pair and "local" in pair
    ]

    for metric in [
        "task_executions",
        "model_calls",
        "cost_microyuan",
        "elapsed_ms"
    ]:

        baseline = sum(
            pair["full"][metric]
            for pair in matched_pairs
        )

        optimized = sum(
            pair["local"][metric]
            for pair in matched_pairs
        )

        comparison[metric] = (
            round(
                (baseline - optimized)
                / baseline * 100,
                2
            )
            if baseline > 0
            else None
        )

    return {
        "strategies": output,

        "paired_trials": len(matched_pairs),

        "reduction_percent": comparison
    }


async def main(repeats):

    rows = []

    # 每种策略先预热一次
    # 预热不计入最终实验报告
    for strategy in ["full", "local"]:

        print("[WARMUP]", strategy)

        await run_trial(
            strategy,
            trial_id=-1
        )

    for i in range(repeats):

        # 交替执行顺序，减少固定顺序的影响
        strategies = (
            ["full", "local"]
            if i % 2 == 0
            else ["local", "full"]
        )

        for strategy in strategies:

            print(
                f"\n[TRIAL {i + 1}] {strategy}"
            )

            row = await run_trial(
                strategy,

                trial_id=i + 1
            )

            rows.append(row)

            print(json.dumps(
                row,
                ensure_ascii=False
            ))

    summary = summarize(rows)

    directory = (
        Path("_local")
        / "artifacts"
        / "day12"
    )

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        directory / "benchmark.csv",
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys())
        )

        writer.writeheader()

        writer.writerows(rows)

    with open(
        directory / "summary.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            summary,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("\n===== BENCHMARK SUMMARY =====")

    print(json.dumps(
        summary,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--repeats",
        type=int,
        default=20
    )

    args = parser.parse_args()

    if args.repeats <= 0:
        parser.error("repeats必须大于0")

    asyncio.run(main(args.repeats))