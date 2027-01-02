import asyncio
import heapq

from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.core.task_graph import TaskGraph, TaskNode


class TaskStatus(str, Enum):

    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class TaskOutcome:

    value: Any = None

    spawned: tuple[TaskNode, ...] = ()


@dataclass
class RunReport:

    states: dict
    results: dict
    errors: dict


class DAGScheduler:

    def __init__(
        self,
        graph: TaskGraph,
        max_workers: int = 4,
        max_nodes: int = 100,
        task_timeout: float = 30
    ):

        if max_workers < 1:

            raise ValueError("并发数量必须大于0")

        if max_nodes < len(graph.nodes):

            raise ValueError("初始任务数量超过限制")

        if task_timeout <= 0:

            raise ValueError("超时时间必须大于0")

        self.initial_graph = graph

        self.max_workers = max_workers
        self.max_nodes = max_nodes
        self.task_timeout = task_timeout

    async def run(self, executor):

        graph = TaskGraph(
            self.initial_graph.nodes.values()
        )

        states = {
            task_id: TaskStatus.PENDING
            for task_id in graph.nodes
        }

        results = {}

        errors = {}

        running = {}

        def refresh_states():

            for task_id in graph.topological_order():

                if states[task_id] != TaskStatus.PENDING:

                    continue

                node = graph.nodes[task_id]

                dependency_states = [
                    states[dependency]
                    for dependency in node.depends_on
                ]

                if any(
                    state in (
                        TaskStatus.FAILED,
                        TaskStatus.BLOCKED
                    )
                    for state in dependency_states
                ):

                    states[task_id] = TaskStatus.BLOCKED

                    errors[task_id] = "前置依赖失败"

                elif all(
                    state == TaskStatus.SUCCESS
                    for state in dependency_states
                ):

                    states[task_id] = TaskStatus.READY

        async def execute_node(node):

            inputs = {
                dependency: results[dependency]
                for dependency in node.depends_on
            }

            return await asyncio.wait_for(
                executor(node, inputs),
                timeout=self.task_timeout
            )

        try:

            while True:

                refresh_states()

                ranks = graph.critical_path_ranks()

                ready_heap = []

                for task_id, state in states.items():

                    if state == TaskStatus.READY:

                        node = graph.nodes[task_id]

                        heapq.heappush(
                            ready_heap,
                            (
                                -ranks[task_id],
                                -node.priority,
                                task_id
                            )
                        )

                while (
                    ready_heap
                    and len(running) < self.max_workers
                ):

                    _, _, task_id = heapq.heappop(
                        ready_heap
                    )

                    states[task_id] = TaskStatus.RUNNING

                    node = graph.nodes[task_id]

                    future = asyncio.create_task(
                        execute_node(node)
                    )

                    running[future] = task_id

                    print(f"[RUNNING] {task_id}")

                if not running:

                    unfinished = [
                        task_id
                        for task_id, state in states.items()
                        if state in (
                            TaskStatus.PENDING,
                            TaskStatus.READY,
                            TaskStatus.RUNNING
                        )
                    ]

                    if unfinished:

                        raise RuntimeError(
                            f"无法继续调度: {unfinished}"
                        )

                    break

                done, _ = await asyncio.wait(
                    list(running),
                    return_when=asyncio.FIRST_COMPLETED
                )

                for future in sorted(
                    done,
                    key=lambda item: running[item]
                ):

                    task_id = running.pop(future)

                    try:

                        outcome = future.result()

                        if not isinstance(
                            outcome,
                            TaskOutcome
                        ):

                            raise TypeError(
                                "执行器必须返回TaskOutcome"
                            )

                        spawned = tuple(outcome.spawned)

                        if (
                            len(graph.nodes) + len(spawned)
                            > self.max_nodes
                        ):

                            raise ValueError(
                                "动态任务数量超过上限"
                            )

                        if spawned:

                            graph.add_tasks(spawned)

                            for new_node in spawned:

                                states[new_node.task_id] = (
                                    TaskStatus.PENDING
                                )

                                print(
                                    f"[SPAWNED] {new_node.task_id}"
                                )

                        results[task_id] = outcome.value

                        states[task_id] = TaskStatus.SUCCESS

                        print(f"[SUCCESS] {task_id}")

                    except Exception as exc:

                        states[task_id] = TaskStatus.FAILED

                        errors[task_id] = (
                            f"{type(exc).__name__}: {exc}"
                        )

                        print(f"[FAILED] {task_id}")

        finally:

            for future in running:

                future.cancel()

            if running:

                await asyncio.gather(
                    *running,
                    return_exceptions=True
                )

        return RunReport(
            states=states,
            results=results,
            errors=errors
        )