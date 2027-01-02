import asyncio
import json
import time
import uuid

from contextvars import ContextVar
from dataclasses import replace

from sqlalchemy import (
    Table,
    Column,
    BigInteger,
    String,
    DateTime,
    ForeignKey,
    insert,
    select,
    func
)

from sqlalchemy.dialects.postgresql import JSONB

from app.persistence.database import metadata
from app.persistence.store import PostgresRunStore
from app.persistence.run_store import api_jobs

from app.routing.router import ModelRouter
from app.services.run_service import Observer


run_events = Table(
    "run_events",

    metadata,

    Column(
        "event_id",
        BigInteger,
        primary_key=True,
        autoincrement=True
    ),

    Column(
        "run_id",
        String(80),
        ForeignKey(api_jobs.c.run_id),
        index=True,
        nullable=False
    ),

    Column(
        "event",
        String(80),
        nullable=False
    ),

    Column(
        "data",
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


current_role = ContextVar(
    "current_role",
    default="unknown"
)


class EventObserver(Observer):

    def __init__(self, engine):

        self.engine = engine

        self.lock = asyncio.Lock()

    async def emit(self, run_id, event, data):

        # 序列化事件写入，避免事件先编号后乱序提交
        async with self.lock:

            async with self.engine.begin() as conn:

                result = await conn.execute(
                    insert(run_events)
                    .values(
                        run_id=run_id,
                        event=event,
                        data=data
                    )
                    .returning(run_events.c.event_id)
                )

                event_id = result.scalar_one()

            record = {
                "event_id": event_id,
                "trace_id": run_id,
                "event": event,
                "data": data
            }

            print(
                json.dumps(
                    record,
                    ensure_ascii=False
                ),
                flush=True
            )

        return event_id

    async def read(
        self,
        run_id,
        after=0,
        limit=100
    ):

        async with self.engine.connect() as conn:

            result = await conn.execute(
                select(run_events)
                .where(
                    run_events.c.run_id == run_id,
                    run_events.c.event_id > after
                )
                .order_by(run_events.c.event_id)
                .limit(limit)
            )

            rows = []

            for row in result.mappings():

                item = dict(row)

                item["created_at"] = (
                    item["created_at"].isoformat()
                )

                rows.append(item)

            return rows

    async def metrics(self, run_id):

        cursor = 0

        started = 0
        completed = 0
        successful = 0

        model_latency_ms = 0.0

        known_tokens = 0
        unknown_usage_calls = 0

        saved_receipts = 0

        attempt_durations = []

        while True:

            rows = await self.read(
                run_id,
                after=cursor
            )

            if not rows:
                break

            for row in rows:

                cursor = row["event_id"]

                data = row["data"]

                event = row["event"]

                if event == "MODEL_START":

                    started += 1

                elif event == "MODEL_END":

                    completed += 1

                    model_latency_ms += data[
                        "duration_ms"
                    ]

                    if data["status"] == "success":
                        successful += 1

                    prompt = data.get("prompt_tokens")
                    completion = data.get(
                        "completion_tokens"
                    )

                    if (
                        type(prompt) is int
                        and type(completion) is int
                        and prompt >= 0
                        and completion >= 0
                    ):

                        known_tokens += (
                            prompt + completion
                        )

                    else:

                        unknown_usage_calls += 1

                elif event == "TASK_SAVED":

                    saved_receipts += 1

                elif event == "RUN_ATTEMPT_END":

                    attempt_durations.append(
                        data["duration_ms"]
                    )

        return {
            "model_calls_started": started,
            "model_calls_completed": completed,
            "model_calls_successful": successful,
            "model_latency_ms": round(
                model_latency_ms, 2
            ),
            "known_tokens": known_tokens,
            "unknown_usage_calls": unknown_usage_calls,
            "receipt_writes": saved_receipts,
            "completed_attempt_durations_ms": (
                attempt_durations
            )
        }

    def make_store(self, engine, run_id):

        return ObservedRunStore(
            engine,
            run_id,
            self
        )

    def make_router(
        self,
        models,
        budget,
        run_id,
        span_id
    ):

        wrapped_models = [

            replace(
                model,

                gateway=ObservedGateway(
                    gateway=model.gateway,
                    model_name=model.name,
                    observer=self,
                    run_id=run_id,
                    parent_span_id=span_id
                )
            )

            for model in models
        ]

        return ObservedRouter(
            wrapped_models,
            budget,
            mode="adaptive"
        )


class ObservedRunStore(PostgresRunStore):

    def __init__(
        self,
        engine,
        run_id,
        observer
    ):

        super().__init__(engine, run_id)

        self.observer = observer

    async def checkpoint(
        self,
        state,
        invalid_ids=()
    ):

        await super().checkpoint(
            state,
            invalid_ids=invalid_ids
        )

        row = await self.load_run()

        await self.observer.emit(
            self.run_id,

            "CHECKPOINT",

            {
                "phase": row["phase"],
                "revision": row["revision"],
                "invalidated": sorted(invalid_ids)
            }
        )

        if (
            state["phase"] == "verify"
            and state.get("rounds")
        ):

            record = state["rounds"][-1]

            await self.observer.emit(
                self.run_id,

                "DAG_ROUND_FINISHED",

                {
                    "attempt": record["attempt"],
                    "executed": record["executed"],
                    "reused": record["reused"],
                    "failed": record["failed"],
                    "states": record["states"]
                }
            )

    async def put_receipt(self, receipt):

        await super().put_receipt(receipt)

        await self.observer.emit(
            self.run_id,

            "TASK_SAVED",

            {
                "task_id": receipt["task_id"],
                "action": receipt["action"]
            }
        )


class ObservedRouter(ModelRouter):

    async def chat(
        self,
        role,
        messages,
        **kwargs
    ):

        token = current_role.set(role)

        try:

            return await super().chat(
                role,
                messages,
                **kwargs
            )

        finally:

            current_role.reset(token)


class ObservedGateway:

    def __init__(
        self,
        gateway,
        model_name,
        observer,
        run_id,
        parent_span_id
    ):

        self.gateway = gateway

        self.model_name = model_name

        self.observer = observer

        self.run_id = run_id

        self.parent_span_id = parent_span_id

    async def chat(self, messages, **kwargs):

        span_id = uuid.uuid4().hex

        role = current_role.get()

        await self.observer.emit(
            self.run_id,

            "MODEL_START",

            {
                "span_id": span_id,
                "parent_span_id": (
                    self.parent_span_id
                ),
                "role": role,
                "model": self.model_name
            }
        )

        started = time.perf_counter()

        result = None

        status = "error"

        try:

            result = await self.gateway.chat(
                messages,
                **kwargs
            )

            status = "success"

            return result

        except asyncio.CancelledError:

            status = "cancelled"

            raise

        finally:

            elapsed_ms = round(
                (
                    time.perf_counter()
                    - started
                ) * 1000,

                2
            )

            await self.observer.emit(
                self.run_id,

                "MODEL_END",

                {
                    "span_id": span_id,

                    "parent_span_id": (
                        self.parent_span_id
                    ),

                    "role": role,

                    "model": self.model_name,

                    "status": status,

                    "duration_ms": elapsed_ms,

                    "prompt_tokens": getattr(
                        result,
                        "prompt_tokens",
                        None
                    ),

                    "completion_tokens": getattr(
                        result,
                        "completion_tokens",
                        None
                    )
                }
            )