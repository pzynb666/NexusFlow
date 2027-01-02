from collections import deque


def build_successors(graph):

    successors = {
        task_id: []

        for task_id in graph.nodes
    }

    for task_id, node in graph.nodes.items():

        for dependency in node.depends_on:

            successors[dependency].append(task_id)

    return successors


def affected_tasks(graph, failed_ids):

    successors = build_successors(graph)

    failed_ids = set(failed_ids)

    unknown = failed_ids - set(graph.nodes)

    if unknown:

        raise ValueError(
            f"不存在的任务节点: {unknown}"
        )

    queue = deque(failed_ids)

    visited = set(failed_ids)

    while queue:

        current = queue.popleft()

        for successor in successors[current]:

            if successor not in visited:

                visited.add(successor)

                queue.append(successor)

    return visited