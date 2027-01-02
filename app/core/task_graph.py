from collections import deque
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType


@dataclass(frozen=True)
class TaskNode:

    task_id: str
    depends_on: tuple[str, ...] = ()
    estimated_seconds: float = 1.0
    priority: int = 0


class TaskGraph:

    def __init__(self, nodes=()):

        self._nodes = {}
        self.add_tasks(nodes)

    @property
    def nodes(self):

        return MappingProxyType(self._nodes)

    @staticmethod
    def _topology(nodes):

        indegree = {
            task_id: 0
            for task_id in nodes
        }

        successors = {
            task_id: []
            for task_id in nodes
        }

        for task_id, node in nodes.items():

            if len(set(node.depends_on)) != len(node.depends_on):

                raise ValueError(
                    f"重复依赖: {task_id}"
                )

            for dependency in node.depends_on:

                if dependency not in nodes:

                    raise ValueError(
                        f"不存在的依赖: {dependency}"
                    )

                indegree[task_id] += 1

                successors[dependency].append(task_id)

        ready = deque(
            task_id
            for task_id, degree in indegree.items()
            if degree == 0
        )

        order = []

        while ready:

            current = ready.popleft()

            order.append(current)

            for successor in successors[current]:

                indegree[successor] -= 1

                if indegree[successor] == 0:

                    ready.append(successor)

        if len(order) != len(nodes):

            raise ValueError("任务图存在循环依赖")

        return order, successors

    def add_tasks(self, new_nodes):

        candidate = dict(self._nodes)

        for node in new_nodes:

            if not node.task_id.strip():

                raise ValueError("任务ID不能为空")

            if node.task_id in candidate:

                raise ValueError(
                    f"任务ID重复: {node.task_id}"
                )

            if (
                not isfinite(node.estimated_seconds)
                or node.estimated_seconds <= 0
            ):

                raise ValueError("预计执行时间必须大于0")

            candidate[node.task_id] = node

        # 检查候选图是否合法
        self._topology(candidate)

        # 验证通过才更新原图
        self._nodes = candidate

    def remove_task(self, task_id):

        if task_id not in self._nodes:

            raise KeyError(task_id)

        for node in self._nodes.values():

            if task_id in node.depends_on:

                raise ValueError(
                    "该节点仍被其他任务依赖"
                )

        candidate = dict(self._nodes)

        del candidate[task_id]

        self._nodes = candidate

    def topological_order(self):

        order, _ = self._topology(
            self._nodes
        )

        return order

    def critical_path_ranks(self):

        order, successors = self._topology(
            self._nodes
        )

        ranks = {}

        for task_id in reversed(order):

            node = self._nodes[task_id]

            remaining = max(
                (
                    ranks[successor]
                    for successor in successors[task_id]
                ),
                default=0
            )

            ranks[task_id] = (
                node.estimated_seconds + remaining
            )

        return ranks