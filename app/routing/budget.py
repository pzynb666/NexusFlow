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

    # 返回微元：1元 = 1000000微元
    # 单价为元/百万Token

    cost = (
        Decimal(input_tokens) * Decimal(str(input_price))
        +
        Decimal(output_tokens) * Decimal(str(output_price))
    )

    return int(
        cost.to_integral_value(
            rounding=ROUND_CEILING
        )
    )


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

            raise ValueError("预留不能为负")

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

            self.reserved -= reserved_amount

            self.spent += actual_amount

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