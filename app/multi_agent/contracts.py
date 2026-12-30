from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.task_graph import TaskNode, TaskGraph


Action = Literal[
    "read_orders",
    "read_payments",
    "research_rules",
    "reconcile",
    "report"
]


class TaskSpec(BaseModel):

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(
        min_length=1,
        max_length=40
    )

    action: Action

    depends_on: list[str] = Field(
        default_factory=list
    )


class TaskPlan(BaseModel):

    model_config = ConfigDict(extra="forbid")

    tasks: list[TaskSpec] = Field(
        min_length=5,
        max_length=5
    )


class ReviewResult(BaseModel):

    passed: bool

    reason: str


def validate_plan(plan: TaskPlan):

    actions = {}

    for task in plan.tasks:

        if task.action in actions:

            raise ValueError("重复任务动作")

        actions[task.action] = task

    required = {
        "read_orders",
        "read_payments",
        "research_rules",
        "reconcile",
        "report"
    }

    if set(actions) != required:

        raise ValueError("缺少必要任务")

    dependencies = {
        actions["read_orders"].task_id,
        actions["read_payments"].task_id,
        actions["research_rules"].task_id
    }

    reconcile = actions["reconcile"]

    if not dependencies.issubset(
        reconcile.depends_on
    ):

        raise ValueError("核对任务缺少依赖")

    if reconcile.task_id not in actions[
        "report"
    ].depends_on:

        raise ValueError("报告必须依赖核对结果")

    estimates = {
        "read_orders": 0.5,
        "read_payments": 0.5,
        "research_rules": 1.0,
        "reconcile": 3.0,
        "report": 0.2
    }

    return TaskGraph([
        TaskNode(
            task_id=task.task_id,
            depends_on=tuple(task.depends_on),
            estimated_seconds=estimates[
                task.action
            ]
        )
        for task in plan.tasks
    ])