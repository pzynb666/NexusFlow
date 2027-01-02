import uuid

from sqlalchemy import (
    Table,
    Column,
    String,
    Integer,
    DateTime,
    select,
    insert,
    update,
    func
)

from sqlalchemy.dialects.postgresql import JSONB

from app.persistence.database import metadata


api_jobs = Table(
    "api_jobs",

    metadata,

    Column(
        "run_id",
        String(80),
        primary_key=True
    ),

    Column(
        "status",
        String(20),
        nullable=False,
        index=True
    ),

    Column(
        "payload",
        JSONB,
        nullable=False
    ),

    Column(
        "claims",
        Integer,
        nullable=False
    ),

    Column(
        "error",
        String(200),
        nullable=True
    ),

    Column(
        "created_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    ),

    Column(
        "updated_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
)


class JobStore:

    def __init__(self, engine):
        self.engine = engine

    async def create(self, payload):

        run_id = "api-" + uuid.uuid4().hex

        async with self.engine.begin() as conn:

            await conn.execute(
                insert(api_jobs).values(
                    run_id=run_id,
                    status="queued",
                    payload=payload,
                    claims=0
                )
            )

        return run_id

    async def get(self, run_id):

        async with self.engine.connect() as conn:

            result = await conn.execute(
                select(api_jobs).where(
                    api_jobs.c.run_id == run_id
                )
            )

            row = result.mappings().first()

            return dict(row) if row else None

    async def claim_next(self):

        async with self.engine.begin() as conn:

            result = await conn.execute(
                select(api_jobs)
                .where(api_jobs.c.status == "queued")
                .order_by(
                    api_jobs.c.created_at,
                    api_jobs.c.run_id
                )
                .limit(1)
                .with_for_update(skip_locked=True)
            )

            row = result.mappings().first()

            if row is None:
                return None

            job = dict(row)

            job["status"] = "running"
            job["claims"] += 1

            await conn.execute(
                update(api_jobs)
                .where(
                    api_jobs.c.run_id == job["run_id"]
                )
                .values(
                    status="running",
                    claims=job["claims"],
                    updated_at=func.now()
                )
            )

            return job

    async def finish(self, run_id, status, error=None):

        if status not in {
            "succeeded",
            "failed",
            "interrupted"
        }:
            raise ValueError("非法结束状态")

        async with self.engine.begin() as conn:

            await conn.execute(
                update(api_jobs)
                .where(
                    api_jobs.c.run_id == run_id,
                    api_jobs.c.status == "running"
                )
                .values(
                    status=status,
                    error=error,
                    updated_at=func.now()
                )
            )

    async def recover_interrupted(self):

        async with self.engine.begin() as conn:

            await conn.execute(
                update(api_jobs)
                .where(api_jobs.c.status == "running")
                .values(
                    status="interrupted",
                    error="上次服务异常退出",
                    updated_at=func.now()
                )
            )

    async def requeue(self, run_id):

        async with self.engine.begin() as conn:

            result = await conn.execute(
                update(api_jobs)
                .where(
                    api_jobs.c.run_id == run_id,
                    api_jobs.c.status == "interrupted"
                )
                .values(
                    status="queued",
                    error=None,
                    updated_at=func.now()
                )
                .returning(api_jobs.c.run_id)
            )

            return result.scalar_one_or_none() is not None