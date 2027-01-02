import os

from getpass import getpass

from sqlalchemy import (
    MetaData,
    Table,
    Column,
    String,
    Integer,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    func
)

from sqlalchemy.engine import URL

from sqlalchemy.dialects.postgresql import JSONB

from sqlalchemy.ext.asyncio import create_async_engine


metadata = MetaData()


workflow_runs = Table(
    "workflow_runs",

    metadata,

    Column(
        "run_id",
        String(80),
        primary_key=True
    ),

    Column(
        "backend",
        String(20),
        nullable=False
    ),

    Column(
        "phase",
        String(20),
        nullable=False
    ),

    Column(
        "state",
        JSONB,
        nullable=False
    ),

    Column(
        "revision",
        Integer,
        nullable=False
    ),

    Column(
        "updated_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
)


workflow_checkpoints = Table(
    "workflow_checkpoints",

    metadata,

    Column(
        "run_id",
        String(80),

        ForeignKey(
            "workflow_runs.run_id"
        ),

        primary_key=True
    ),

    Column(
        "revision",
        Integer,
        primary_key=True
    ),

    Column(
        "phase",
        String(20),
        nullable=False
    ),

    Column(
        "state",
        JSONB,
        nullable=False
    ),

    Column(
        "created_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
)


task_receipts = Table(
    "task_receipts",

    metadata,

    Column(
        "run_id",
        String(80),

        ForeignKey(
            "workflow_runs.run_id"
        ),

        primary_key=True
    ),

    Column(
        "task_id",
        String(40),
        primary_key=True
    ),

    Column(
        "receipt",
        JSONB,
        nullable=False
    ),

    Column(
        "updated_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
)


budget_accounts = Table(
    "budget_accounts",

    metadata,

    Column(
        "run_id",
        String(80),

        ForeignKey(
            "workflow_runs.run_id"
        ),

        primary_key=True
    ),

    Column(
        "limit_microyuan",
        BigInteger,
        nullable=False
    ),

    Column(
        "spent",
        BigInteger,
        nullable=False
    ),

    Column(
        "reserved",
        BigInteger,
        nullable=False
    ),

    Column(
        "halted",
        Boolean,
        nullable=False
    )
)


budget_reservations = Table(
    "budget_reservations",

    metadata,

    Column(
        "reservation_id",
        String(32),
        primary_key=True
    ),

    Column(
        "run_id",
        String(80),

        ForeignKey(
            "budget_accounts.run_id"
        ),

        nullable=False,
        index=True
    ),

    Column(
        "quoted",
        BigInteger,
        nullable=False
    ),

    Column(
        "actual",
        BigInteger,
        nullable=True
    ),

    Column(
        "status",
        String(20),
        nullable=False
    ),

    Column(
        "created_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    ),

    Column(
        "settled_at",
        DateTime(timezone=True),
        nullable=True
    )
)


def build_engine():

    password = (
        os.getenv("NEXUSFLOW_DB_PASSWORD")

        or getpass(
            "NexusFlow database password: "
        )
    )

    url = URL.create(

        drivername="postgresql+asyncpg",

        username="nexusflow",

        password=password,

        host="127.0.0.1",

        port=5432,

        database="nexusflow"
    )

    return create_async_engine(

        url,

        pool_pre_ping=True,

        pool_size=5,

        max_overflow=5
    )


async def init_database(engine):

    async with engine.begin() as conn:

        await conn.run_sync(
            metadata.create_all
        )