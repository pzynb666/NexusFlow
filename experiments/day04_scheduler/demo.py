import asyncio
import time

from app.core.task_graph import TaskNode, TaskGraph

from app.core.scheduler import (
    DAGScheduler,
    TaskOutcome
)


def build_graph():

    return TaskGraph([
        TaskNode(
            "read_orders",
            estimated_seconds=0.6
        ),
        TaskNode(
            "read_payments",
            estimated_seconds=0.6
        ),
        TaskNode(
            "read_rules",
            estimated_seconds=0.4
        ),
        TaskNode(
            "inspect",
            ("read_orders", "read_payments"),
            estimated_seconds=0.2
        )
    ])


async def simulated_executor(node, inputs):

    await asyncio.sleep(
        node.estimated_seconds
    )

    if node.task_id == "read_orders":

        return TaskOutcome([10000, 14000])

    if node.task_id == "read_payments":

        return TaskOutcome(22000)

    if node.task_id == "read_rules":

        return TaskOutcome({
            "tolerance_cents": 0
        })

    if node.task_id == "inspect":

        return TaskOutcome(
            value={
                "orders": inputs["read_orders"],
                "paid_cents": inputs["read_payments"]
            },
            spawned=(
                TaskNode(
                    "reconcile",
                    ("inspect", "read_rules"),
                    estimated_seconds=0.4
                ),
                TaskNode(
                    "report",
                    ("reconcile",),
                    estimated_seconds=0.2
                )
            )
        )

    if node.task_id == "reconcile":

        data = inputs["inspect"]

        expected = sum(data["orders"])

        paid = data["paid_cents"]

        difference = expected - paid

        return TaskOutcome({
            "expected_cents": expected,
            "paid_cents": paid,
            "difference_cents": difference,
            "matched": (
                abs(difference)
                <= inputs["read_rules"]["tolerance_cents"]
            )
        })

    if node.task_id == "report":

        return TaskOutcome(
            inputs["reconcile"]
        )

    raise ValueError("未知任务")


async def experiment(workers):

    graph = build_graph()

    scheduler = DAGScheduler(
        graph,
        max_workers=workers
    )

    start = time.perf_counter()

    result = await scheduler.run(
        simulated_executor
    )

    elapsed = time.perf_counter() - start

    print("\n最终报告:", result.results.get("report"))

    print("错误:", result.errors)

    print(
        f"Worker数量: {workers}, "
        f"耗时: {elapsed:.3f}s"
    )

    return elapsed


async def main():

    print("===== 串行实验 =====")

    serial = await experiment(1)

    print("\n===== 并发实验 =====")

    parallel = await experiment(3)

    print("\n加速比:", serial / parallel)


if __name__ == "__main__":

    asyncio.run(main())