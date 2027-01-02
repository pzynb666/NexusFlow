import pytest

from app.core.task_graph import TaskGraph, TaskNode


def test_topological_order():

    graph = TaskGraph([
        TaskNode("D", ("B", "C")),
        TaskNode("B", ("A",)),
        TaskNode("A"),
        TaskNode("C", ("A",))
    ])

    order = graph.topological_order()

    positions = {
        node: i
        for i, node in enumerate(order)
    }

    assert positions["A"] < positions["B"]
    assert positions["A"] < positions["C"]
    assert positions["B"] < positions["D"]
    assert positions["C"] < positions["D"]


def test_cycle():

    with pytest.raises(ValueError):

        TaskGraph([
            TaskNode("A", ("B",)),
            TaskNode("B", ("A",))
        ])


def test_missing_dependency():

    with pytest.raises(ValueError):

        TaskGraph([
            TaskNode("A", ("unknown",))
        ])


def test_atomic_update():

    graph = TaskGraph([
        TaskNode("A")
    ])

    with pytest.raises(ValueError):

        graph.add_tasks([
            TaskNode("B", ("C",)),
            TaskNode("C", ("B",))
        ])

    assert set(graph.nodes) == {"A"}


def test_critical_path():

    graph = TaskGraph([
        TaskNode("A", estimated_seconds=2),
        TaskNode("B", ("A",), 8),
        TaskNode("C", ("A",), 3),
        TaskNode("D", ("B", "C"), 2)
    ])

    ranks = graph.critical_path_ranks()

    assert ranks["A"] == 12
    assert ranks["B"] == 10
    assert ranks["C"] == 5
    assert ranks["D"] == 2


def test_remove():

    graph = TaskGraph([
        TaskNode("A"),
        TaskNode("B", ("A",))
    ])

    with pytest.raises(ValueError):

        graph.remove_task("A")

    graph.remove_task("B")

    assert set(graph.nodes) == {"A"}