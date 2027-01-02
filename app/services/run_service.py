import asyncio
import logging
import os
import time
import uuid

import httpx

from app.persistence.run_store import JobStore
from app.persistence.store import PostgresRunStore
from app.persistence.budget import PersistentBudgetManager

from app.routing.router import ModelRouter
from app.multi_agent.agents import WorkerAgent

from experiments.day08_recovery.demo import (
    initial_state,
    build_mock_models,
    execute_case,
    FaultInjectionWorker
)

from experiments.day09_persistence.demo import (
    build_live_models,
    CrashWorker
)


logger = logging.getLogger(__name__)


class Observer:
    """
    Day 10暂时不记录事件。
    Day 11将通过继承这个类接入可观测性。
    """

    async def emit(self, run_id, event, data):
        pass

    def make_store(self, engine, run_id):
        return PostgresRunStore(engine, run_id)

    def make_router(
        self,
        models,
        budget,
        run_id,
        span_id
    ):
        return ModelRouter(
            models,
            budget,
            mode="adaptive"
        )


class RunService:

    def __init__(self, engine, observer=None):

        self.engine = engine
        self.jobs = JobStore(engine)
        self.observer = observer or Observer()

    async def submit(self, payload):

        return await self.jobs.create(payload)

    async def status(self, run_id):

        job = await self.jobs.get(run_id)

        if job is None:
            return None

        store = PostgresRunStore(
            self.engine,
            run_id
        )

        row = await store.load_run()

        result = {
            "run_id": run_id,
            "status": job["status"],
            "claims": job["claims"],
            "error": job["error"],
            "mode": job["payload"]["mode"],
            "phase": None,
            "revision": None,
            "saved_tasks": [],
            "budget": None,
            "result": None
        }

        if row is not None:

            receipts = await store.load_receipts()

            budget = await PersistentBudgetManager.open(
                self.engine,
                run_id
            )

            result.update({
                "phase": row["phase"],
                "revision": row["revision"],
                "saved_tasks": sorted(receipts),
                "budget": budget.snapshot(),
                "result": row["state"].get("final")
            })

        return result

    async def resume(self, run_id):

        return await self.jobs.requeue(run_id)

    async def execute_job(self, job):

        run_id = job["run_id"]

        payload = job["payload"]

        observer = self.observer

        store = observer.make_store(
            self.engine,
            run_id
        )

        span_id = uuid.uuid4().hex

        started = time.perf_counter()

        try:

            await observer.emit(
                run_id,
                "RUN_ATTEMPT_START",
                {
                    "span_id": span_id,
                    "claim": job["claims"]
                }
            )

            async with store.lock():

                row = await store.load_run()

                if row is None:

                    state = initial_state()

                    state.update({
                        "request": payload["goal"],
                        "orders": payload["orders"],
                        "paid_cents": payload["paid_cents"]
                    })

                    await store.create_run(
                        state,
                        backend=payload["mode"],
                        budget_limit=payload[
                            "budget_microyuan"
                        ]
                    )

                else:

                    state = row["state"]

                if state["phase"] == "done":

                    final = state["final"]

                else:

                    budget = await (
                        PersistentBudgetManager.open(
                            self.engine,
                            run_id
                        )
                    )

                    if budget.reserved:
                        raise RuntimeError(
                            "存在未结算预算，需先核对"
                        )

                    async with httpx.AsyncClient(
                        timeout=120,
                        trust_env=False
                    ) as client:

                        if payload["mode"] == "live":

                            if not os.getenv("VLLM_API_KEY"):
                                raise RuntimeError(
                                    "未配置VLLM_API_KEY"
                                )

                            models = build_live_models(
                                client
                            )

                        else:

                            models = build_mock_models()

                        router = observer.make_router(
                            models,
                            budget,
                            run_id,
                            span_id
                        )

                        worker_class = WorkerAgent

                        # 仅第一次领取工作流时注入故障
                        if job["claims"] == 1:

                            if payload["fault"] == "fail_once":

                                worker_class = (
                                    FaultInjectionWorker
                                )

                            elif payload["fault"] == "crash_once":

                                worker_class = CrashWorker

                        result = await execute_case(

                            router,

                            reuse_results=True,

                            worker_class=worker_class,

                            store=store,

                            state=state
                        )

                        final = result["final"]

                status = (
                    "succeeded"
                    if final["success"]
                    else "failed"
                )

                await observer.emit(
                    run_id,
                    "RUN_ATTEMPT_END",
                    {
                        "span_id": span_id,
                        "status": status,
                        "duration_ms": round(
                            (
                                time.perf_counter()
                                - started
                            ) * 1000,
                            2
                        )
                    }
                )

                await self.jobs.finish(
                    run_id,
                    status
                )

        except asyncio.CancelledError:

            await self.jobs.finish(
                run_id,
                "interrupted",
                "服务关闭，工作流中断"
            )

            raise

        except Exception as exc:

            logger.error(
                "Run %s interrupted: %s",
                run_id,
                type(exc).__name__
            )

            try:

                await observer.emit(
                    run_id,
                    "RUN_INTERRUPTED",
                    {
                        "span_id": span_id,
                        "error_type": type(exc).__name__
                    }
                )

            except Exception:

                logger.error(
                    "Failed to save interrupt event"
                )

            await self.jobs.finish(
                run_id,
                "interrupted",
                type(exc).__name__
            )

    async def worker_loop(self):

        print("[WORKER] Background worker started")

        while True:

            try:

                job = await self.jobs.claim_next()

                if job is None:

                    await asyncio.sleep(0.5)

                    continue

                print(
                    "[WORKER] Claimed:",
                    job["run_id"]
                )

                await self.execute_job(job)

            except asyncio.CancelledError:

                raise

            except Exception as exc:

                logger.error(
                    "Worker error: %s",
                    type(exc).__name__
                )

                await asyncio.sleep(2)