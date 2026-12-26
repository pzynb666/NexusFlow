
from pydantic import BaseModel, ConfigDict, Field


class TaskContract(BaseModel):
    """任务执行契约。"""

    model_config = ConfigDict(extra="forbid")

    # 任务编号
    task_id: str = Field(
        min_length=1,
        max_length=64
    )

    # 当前任务目标
    goal: str = Field(
        min_length=1,
        max_length=2000
    )

    # 前置任务编号列表
    depends_on: list[str] = Field(
        default_factory=list
    )

    # 当前任务允许使用的工具
    allowed_tools: list[str] = Field(
        default_factory=list
    )

    # 最大预算，百万分之一美元
    budget_microusd: int = Field(
        ge=0,
        strict=True
    )

    # 任务验收条件
    acceptance_checks: list[str] = Field(
        min_length=1
    )