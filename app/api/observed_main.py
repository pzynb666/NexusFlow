import asyncio
import json

from fastapi import (
    APIRouter,
    Request,
    HTTPException,
    Header,
    Query
)

from fastapi.responses import StreamingResponse

from app.api.main import create_app

from app.observability.events import EventObserver


router = APIRouter()

TERMINAL_STATES = {
    "succeeded",
    "failed",
    "interrupted"
}


async def check_run(request, run_id):

    service = request.app.state.service

    job = await service.jobs.get(run_id)

    if job is None:

        raise HTTPException(
            status_code=404,
            detail="工作流不存在"
        )

    return job


@router.get("/api/runs/{run_id}/events")
async def get_events(
    run_id: str,

    request: Request,

    after: int = Query(default=0, ge=0),

    limit: int = Query(
        default=100,
        ge=1,
        le=1000
    )
):

    await check_run(request, run_id)

    observer = request.app.state.observer

    return await observer.read(
        run_id,
        after=after,
        limit=limit
    )


@router.get("/api/runs/{run_id}/metrics")
async def get_metrics(
    run_id: str,
    request: Request
):

    await check_run(request, run_id)

    observer = request.app.state.observer

    return await observer.metrics(run_id)


@router.get("/api/runs/{run_id}/stream")
async def stream_events(

    run_id: str,

    request: Request,

    after: int = Query(default=0, ge=0),

    last_event_id: str | None = Header(default=None)
):

    await check_run(request, run_id)

    try:

        cursor = max(
            after,
            int(last_event_id or 0)
        )

    except ValueError:

        raise HTTPException(
            status_code=400,
            detail="无效的Last-Event-ID"
        )

    observer = request.app.state.observer

    service = request.app.state.service

    async def generate():

        nonlocal cursor

        while True:

            if await request.is_disconnected():
                break

            job = await service.jobs.get(run_id)

            if job is None:
                break

            rows = await observer.read(
                run_id,
                after=cursor
            )

            for row in rows:

                cursor = row["event_id"]

                data = json.dumps(
                    row,
                    ensure_ascii=False
                )

                yield (
                    f"id: {cursor}\n"
                    f"data: {data}\n\n"
                )

            if rows:
                continue

            if job["status"] in TERMINAL_STATES:

                terminal = json.dumps({
                    "status": job["status"],
                    "event": "STREAM_END"
                })

                yield (
                    "event: end\n"
                    f"data: {terminal}\n\n"
                )

                break

            # SSE心跳，避免连接长时间无数据
            yield ": heartbeat\n\n"

            await asyncio.sleep(1)

    return StreamingResponse(
        generate(),

        media_type="text/event-stream",

        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )


app = create_app(
    observer_factory=EventObserver,
    extra_router=router
)