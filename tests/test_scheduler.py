import asyncio

from app.core.task_graph import TaskGraph, TaskNode

from app.core.scheduler import (
    DAGScheduler,
    TaskOutcome,
    TaskStatus
)


def test_parallel():

    active = 0
    peak = 0

    async def executor(node, inputs):

        nonlocal active, peak

        active += 1

        peak = max(peak, active)

        await asyncio.sleep(0.02)

        active -= 1

        return TaskOutcome(node.task_id)

    graph = TaskGraph([
        TaskNode("A"),
        TaskNode("B"),
        TaskNode("C", ("A", "B"))
    ])

    scheduler = DAGScheduler(
        graph,
        max_workers=2
    )

    report = asyncio.run(
        scheduler.run(executor)
    )

    assert peak == 2

    assert all(
        state == TaskStatus.SUCCESS
        for state in report.states.values()
    )


def test_failure_propagation():

    async def executor(node, inputs):

        if node.task_id == "A":

            raise RuntimeError("模拟失败")

        return TaskOutcome("ok")

    graph = TaskGraph([
        TaskNode("A"),
        TaskNode("B", ("A",)),
        TaskNode("C"),
        TaskNode("D", ("B",))
    ])

    report = asyncio.run(
        DAGScheduler(graph).run(executor)
    )

    assert report.states["A"] == TaskStatus.FAILED

    assert report.states["B"] == TaskStatus.BLOCKED

    assert report.states["C"] == TaskStatus.SUCCESS

    assert report.states["D"] == TaskStatus.BLOCKED


def test_dynamic_insertion():

    async def executor(node, inputs):

        if node.task_id == "A":

            return TaskOutcome(
                value=10,
                spawned=(
                    TaskNode("B", ("A",)),
                )
            )

        return TaskOutcome(
            inputs["A"] * 2
        )

    graph = TaskGraph([
        TaskNode("A")
    ])

    report = asyncio.run(
        DAGScheduler(graph).run(executor)
    )

    assert report.results["B"] == 20

    assert set(graph.nodes) == {"A"}


def test_invalid_insertion():

    async def executor(node, inputs):

        return TaskOutcome(
            spawned=(
                TaskNode("A"),
            )
        )

    graph = TaskGraph([
        TaskNode("A")
    ])

    report = asyncio.run(
        DAGScheduler(graph).run(executor)
    )

    assert report.states["A"] == TaskStatus.FAILED


def test_timeout():

    async def executor(node, inputs):

        await asyncio.sleep(0.1)

        return TaskOutcome()

    graph = TaskGraph([
        TaskNode("A"),
        TaskNode("B", ("A",))
    ])

    scheduler = DAGScheduler(
        graph,
        task_timeout=0.01
    )

    report = asyncio.run(
        scheduler.run(executor)
    )

    assert report.states["A"] == TaskStatus.FAILED

    assert "TimeoutError" in report.errors["A"]

    assert report.states["B"] == TaskStatus.BLOCKED


def test_priority():

    order = []

    async def executor(node, inputs):

        order.append(node.task_id)

        return TaskOutcome()

    graph = TaskGraph([
        TaskNode("short", estimated_seconds=1),
        TaskNode("long", estimated_seconds=5)
    ])

    scheduler = DAGScheduler(
        graph,
        max_workers=1
    )

    asyncio.run(
        scheduler.run(executor)
    )

    assert order == ["long", "short"]