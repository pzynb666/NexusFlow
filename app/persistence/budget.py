import asyncio
import uuid

from contextvars import ContextVar

from sqlalchemy import (
    select,
    insert,
    update,
    func
)

from app.persistence.database import (
    budget_accounts,
    budget_reservations
)


class PersistentBudgetManager:

    def __init__(
        self,
        engine,
        run_id
    ):

        self.engine = engine

        self.run_id = run_id

        self._cache = {}

        self._lock = asyncio.Lock()

        self._reservation_id = ContextVar(
            "reservation_id",
            default=None
        )

    @classmethod
    async def open(
        cls,
        engine,
        run_id
    ):

        manager = cls(engine, run_id)

        await manager.refresh()

        return manager

    async def refresh(self):

        async with self._lock:

            async with self.engine.connect() as conn:

                result = await conn.execute(

                    select(budget_accounts).where(

                        budget_accounts.c.run_id
                        == self.run_id
                    )
                )

                self._cache = dict(
                    result.mappings().one()
                )

        return self.snapshot()

    @property
    def limit(self):

        return self._cache["limit_microyuan"]

    @property
    def spent(self):

        return self._cache["spent"]

    @property
    def reserved(self):

        return self._cache["reserved"]

    @property
    def halted(self):

        return self._cache["halted"]

    @property
    def remaining(self):

        return (
            self.limit
            - self.spent
            - self.reserved
        )

    def snapshot(self):

        return {
            "limit": self.limit,
            "spent": self.spent,
            "reserved": self.reserved,
            "remaining": self.remaining,
            "halted": self.halted
        }

    async def reserve(self, amount):

        if type(amount) is not int or amount < 0:

            raise ValueError(
                "预留金额必须为非负整数"
            )

        async with self._lock:

            reservation_id = uuid.uuid4().hex

            async with self.engine.begin() as conn:

                result = await conn.execute(

                    select(budget_accounts).where(

                        budget_accounts.c.run_id
                        == self.run_id

                    ).with_for_update()
                )

                account = dict(
                    result.mappings().one()
                )

                remaining = (

                    account["limit_microyuan"]

                    - account["spent"]

                    - account["reserved"]
                )

                approved = (
                    not account["halted"]

                    and amount <= remaining
                )

                if approved:

                    account["reserved"] += amount

                    await conn.execute(

                        update(budget_accounts).where(

                            budget_accounts.c.run_id
                            == self.run_id

                        ).values(
                            reserved=account["reserved"]
                        )
                    )

                    await conn.execute(

                        insert(budget_reservations).values(

                            reservation_id=reservation_id,

                            run_id=self.run_id,

                            quoted=amount,

                            actual=None,

                            status="reserved"
                        )
                    )

            self._cache = account

            if approved:

                self._reservation_id.set(
                    reservation_id
                )

            return approved

    async def settle(
        self,
        reserved_amount,
        actual_amount
    ):

        if (
            type(reserved_amount) is not int

            or type(actual_amount) is not int

            or reserved_amount < 0

            or actual_amount < 0
        ):

            raise ValueError(
                "无效结算金额"
            )

        reservation_id = (
            self._reservation_id.get()
        )

        if reservation_id is None:

            raise RuntimeError(
                "当前调用没有预算预留记录"
            )

        async with self._lock:

            async with self.engine.begin() as conn:

                account_result = await conn.execute(

                    select(budget_accounts).where(

                        budget_accounts.c.run_id
                        == self.run_id

                    ).with_for_update()
                )

                account = dict(
                    account_result.mappings().one()
                )

                reservation_result = await conn.execute(

                    select(budget_reservations).where(

                        budget_reservations.c.reservation_id
                        == reservation_id,

                        budget_reservations.c.run_id
                        == self.run_id

                    ).with_for_update()
                )

                reservation = dict(
                    reservation_result.mappings().one()
                )

                if reservation["quoted"] != reserved_amount:

                    raise ValueError(
                        "预留金额不匹配"
                    )

                if reservation["status"] == "settled":

                    if reservation["actual"] != actual_amount:

                        raise ValueError(
                            "重复结算金额不一致"
                        )

                else:

                    if (
                        reservation["status"] != "reserved"

                        or reserved_amount > account["reserved"]
                    ):

                        raise RuntimeError(
                            "无效的预算状态"
                        )

                    account["reserved"] -= reserved_amount

                    account["spent"] += actual_amount

                    remaining = (

                        account["limit_microyuan"]

                        - account["spent"]

                        - account["reserved"]
                    )

                    if (
                        actual_amount > reserved_amount

                        or remaining < 0
                    ):

                        account["halted"] = True

                    await conn.execute(

                        update(budget_accounts).where(

                            budget_accounts.c.run_id
                            == self.run_id

                        ).values(

                            reserved=account["reserved"],

                            spent=account["spent"],

                            halted=account["halted"]
                        )
                    )

                    await conn.execute(

                        update(budget_reservations).where(

                            budget_reservations.c.reservation_id
                            == reservation_id

                        ).values(

                            actual=actual_amount,

                            status="settled",

                            settled_at=func.now()
                        )
                    )

            self._cache = account