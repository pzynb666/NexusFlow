from copy import deepcopy

from contextlib import asynccontextmanager

from sqlalchemy import (
    select,
    insert,
    update,
    delete,
    text,
    func
)

from sqlalchemy.dialects.postgresql import (
    insert as pg_insert
)

from app.persistence.database import (
    workflow_runs,
    workflow_checkpoints,
    task_receipts,
    budget_accounts
)


class PostgresRunStore:

    def __init__(
        self,
        engine,
        run_id
    ):

        self.engine = engine

        self.run_id = run_id

    @staticmethod
    def clean_state(state):

        snapshot = deepcopy(state)

        # 执行凭证存放于独立的表中
        # 不在Checkpoint中重复保存

        snapshot.pop("receipts", None)

        return snapshot

    @asynccontextmanager
    async def lock(self):

        # 在当前数据库连接上获取工作流级互斥锁

        async with self.engine.connect() as conn:

            acquired = await conn.scalar(
                text(
                    "SELECT pg_try_advisory_lock("
                    "hashtextextended("
                    "CAST(:run_id AS text), 0))"
                ),
                {
                    "run_id": self.run_id
                }
            )

            await conn.commit()

            if not acquired:

                raise RuntimeError(
                    "该工作流正在被其他进程执行"
                )

            try:

                yield

            finally:

                try:

                    await conn.execute(
                        text(
                            "SELECT pg_advisory_unlock("
                            "hashtextextended("
                            "CAST(:run_id AS text), 0))"
                        ),
                        {
                            "run_id": self.run_id
                        }
                    )

                    await conn.commit()

                except BaseException:

                    # 不把可能仍持有锁的连接
                    # 放回连接池

                    await conn.invalidate()

                    raise

    async def create_run(
        self,
        state,
        backend,
        budget_limit
    ):

        if budget_limit < 0:

            raise ValueError(
                "预算不能为负数"
            )

        snapshot = self.clean_state(state)

        async with self.engine.begin() as conn:

            await conn.execute(
                insert(workflow_runs).values(

                    run_id=self.run_id,

                    backend=backend,

                    phase=state["phase"],

                    state=snapshot,

                    revision=0
                )
            )

            await conn.execute(
                insert(workflow_checkpoints).values(

                    run_id=self.run_id,

                    revision=0,

                    phase=state["phase"],

                    state=snapshot
                )
            )

            await conn.execute(
                insert(budget_accounts).values(

                    run_id=self.run_id,

                    limit_microyuan=budget_limit,

                    spent=0,

                    reserved=0,

                    halted=False
                )
            )

    async def load_run(self):

        async with self.engine.connect() as conn:

            result = await conn.execute(

                select(workflow_runs).where(

                    workflow_runs.c.run_id
                    == self.run_id
                )
            )

            row = result.mappings().first()

            return dict(row) if row else None

    async def checkpoint(
        self,
        state,
        invalid_ids=()
    ):

        snapshot = self.clean_state(state)

        async with self.engine.begin() as conn:

            if invalid_ids:

                await conn.execute(

                    delete(task_receipts).where(

                        task_receipts.c.run_id
                        == self.run_id,

                        task_receipts.c.task_id.in_(
                            sorted(set(invalid_ids))
                        )
                    )
                )

            result = await conn.execute(

                update(workflow_runs).where(

                    workflow_runs.c.run_id
                    == self.run_id

                ).values(

                    phase=state["phase"],

                    state=snapshot,

                    revision=(
                        workflow_runs.c.revision + 1
                    ),

                    updated_at=func.now()

                ).returning(
                    workflow_runs.c.revision
                )
            )

            revision = result.scalar_one()

            await conn.execute(

                insert(workflow_checkpoints).values(

                    run_id=self.run_id,

                    revision=revision,

                    phase=state["phase"],

                    state=snapshot
                )
            )

        print(
            f"[CHECKPOINT] revision={revision}, "
            f"phase={state['phase']}"
        )

    async def put_receipt(self, receipt):

        stmt = pg_insert(
            task_receipts
        ).values(

            run_id=self.run_id,

            task_id=receipt["task_id"],

            receipt=receipt
        )

        stmt = stmt.on_conflict_do_update(

            index_elements=[
                task_receipts.c.run_id,

                task_receipts.c.task_id
            ],

            set_={
                "receipt": stmt.excluded.receipt,

                "updated_at": func.now()
            }
        )

        async with self.engine.begin() as conn:

            await conn.execute(stmt)

        print(
            f"[DB SAVED] {receipt['task_id']}"
        )

    async def load_receipts(self):

        async with self.engine.connect() as conn:

            result = await conn.execute(

                select(

                    task_receipts.c.task_id,

                    task_receipts.c.receipt

                ).where(

                    task_receipts.c.run_id
                    == self.run_id
                )
            )

            return {
                row["task_id"]: row["receipt"]

                for row in result.mappings()
            }