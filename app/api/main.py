import asyncio
import os

from contextlib import asynccontextmanager, suppress

from fastapi import (
    FastAPI,
    Request,
    HTTPException
)

from sqlalchemy import text

from app.api.schemas import RunRequest

from app.persistence.database import (
    build_engine,
    init_database
)

from app.persistence.store import PostgresRunStore

from app.services.run_service import RunService


def create_app(
    observer_factory=None,
    extra_router=None
):

    @asynccontextmanager
    async def lifespan(app):

        engine = build_engine()

        try:

            # 整个服务只允许一个活动后台Worker
            singleton = PostgresRunStore(
                engine,
                "__api_worker_singleton__"
            )

            async with singleton.lock():

                await init_database(engine)

                observer = (
                    observer_factory(engine)
                    if observer_factory is not None
                    else None
                )

                service = RunService(
                    engine,
                    observer=observer
                )

                app.state.engine = engine
                app.state.service = service
                app.state.observer = observer

                # 上次异常退出的运行任务标记为中断
                await (
                    service.jobs.recover_interrupted()
                )

                worker = asyncio.create_task(
                    service.worker_loop()
                )

                print("[API] NexusFlow initialized")

                try:

                    yield

                finally:

                    worker.cancel()

                    with suppress(
                        asyncio.CancelledError
                    ):

                        await worker

        finally:

            await engine.dispose()

    app = FastAPI(
        title="NexusFlow",
        version="1.0.0",
        lifespan=lifespan
    )

    @app.get("/health")
    async def health(request: Request):

        async with (
            request.app.state.engine.connect()
        ) as conn:

            await conn.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "database": "connected"
        }

    @app.post("/api/runs", status_code=202)
    async def submit_run(
        payload: RunRequest,
        request: Request
    ):

        if (
            payload.mode == "live"
            and not os.getenv("VLLM_API_KEY")
        ):

            raise HTTPException(
                status_code=503,
                detail="未配置真实模型API Key"
            )

        service = request.app.state.service

        run_id = await service.submit(
            payload.model_dump()
        )

        return {
            "run_id": run_id,
            "status": "queued"
        }

    @app.get("/api/runs/{run_id}")
    async def get_run(
        run_id: str,
        request: Request
    ):

        service = request.app.state.service

        result = await service.status(run_id)

        if result is None:

            raise HTTPException(
                status_code=404,
                detail="工作流不存在"
            )

        return result

    @app.get("/api/runs/{run_id}/result")
    async def get_result(
        run_id: str,
        request: Request
    ):

        service = request.app.state.service

        record = await service.status(run_id)

        if record is None:

            raise HTTPException(
                status_code=404,
                detail="工作流不存在"
            )

        if record["result"] is None:

            raise HTTPException(
                status_code=409,
                detail="工作流尚未完成"
            )

        return record["result"]

    @app.post(
        "/api/runs/{run_id}/resume",
        status_code=202
    )
    async def resume_run(
        run_id: str,
        request: Request
    ):

        service = request.app.state.service

        job = await service.jobs.get(run_id)

        if job is None:

            raise HTTPException(
                status_code=404,
                detail="工作流不存在"
            )

        resumed = await service.resume(run_id)

        if not resumed:

            raise HTTPException(
                status_code=409,
                detail="只有中断的工作流可以恢复"
            )

        return {
            "run_id": run_id,
            "status": "queued"
        }

    if extra_router is not None:

        app.include_router(extra_router)

    return app


app = create_app()