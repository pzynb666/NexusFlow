from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator


Cents = Annotated[
    int,
    Field(strict=True, ge=0, le=10**12)
]


class RunRequest(BaseModel):

    goal: str = Field(
        default="请核对订单支付情况",
        min_length=1,
        max_length=2000
    )

    orders: list[Cents] = Field(
        default_factory=lambda: [10000, 14000],
        min_length=1,
        max_length=1000
    )

    paid_cents: Cents = 22000

    budget_microyuan: int = Field(
        default=100000,
        gt=0,
        le=10**12,
        strict=True
    )

    mode: Literal["mock", "live"] = "mock"

    fault: Literal[
        "none", "fail_once", "crash_once"
    ] = "none"

    @model_validator(mode="after")
    def validate_fault(self):

        if self.mode == "live" and self.fault != "none":
            raise ValueError(
                "故障注入仅允许在mock模式下使用"
            )

        return self