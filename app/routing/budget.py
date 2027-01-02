import asyncio
from decimal import Decimal, ROUND_CEILING


class BudgetExceeded(RuntimeError):
    pass


def estimate_cost(
    input_tokens,
    output_tokens,
    input_price,
    output_price
):
    # 单价：元 / 百万 Token
    # 返回值：整数微元

    values = [
        Decimal(str(input_tokens)),
        Decimal(str(output_tokens)),
        Decimal(str(input_price)),
        Decimal(str(output_price))
    ]

    if any(
        not x.is_finite() or x < 0
        for x in values
    ):
        raise ValueError("Token和价格必须非负")

    cost = (
        values[0] * values[2]
        + values[1] * values[3]
    )

    return int(cost.to_integral_value(
        rounding=ROUND_CEILING
    ))


class BudgetManager:

    def __init__(self, limit):

        if limit < 0:
            raise ValueError("预算不能为负数")

        self.limit = limit
        self.spent = 0
        self.reserved = 0
        self.halted = False

        self.lock = asyncio.Lock()

    @property
    def remaining(self):

        return (
            self.limit
            - self.spent
            - self.reserved
        )

    async def reserve(self, amount):

        if amount < 0:
            raise ValueError("预留金额不能为负数")

        async with self.lock:

            if self.halted:
                return False

            if amount > self.remaining:
                return False

            self.reserved += amount

            return True

    async def settle(
        self,
        reserved_amount,
        actual_amount
    ):

        async with self.lock:

            if (
                reserved_amount < 0
                or actual_amount < 0
                or reserved_amount > self.reserved
            ):
                raise ValueError("无效预算结算")

            self.reserved -= reserved_amount
            self.spent += actual_amount

            # 实际费用超出估算时，暂停后续调用
            if (
                actual_amount > reserved_amount
                or self.remaining < 0
            ):
                self.halted = True

    def snapshot(self):

        return {
            "limit": self.limit,
            "spent": self.spent,
            "reserved": self.reserved,
            "remaining": self.remaining,
            "halted": self.halted
        }