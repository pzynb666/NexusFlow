import json
import time
import uuid

from fastapi import Request

from sqlalchemy import select, func

from app.api.web_main import app

from app.persistence.run_store import api_jobs


@app.middleware("http")
async def request_tracking(

    request: Request,

    call_next
):

    request_id = uuid.uuid4().hex

    request.state.request_id = request_id

    started = time.perf_counter()

    status_code = 500

    try:

        response = await call_next(request)

        status_code = response.status_code

        response.headers["X-Request-ID"] = (

            request_id
        )

        return response

    finally:

        elapsed_ms = (

            time.perf_counter() - started

        ) * 1000

        route = request.scope.get("route")

        path = (

            getattr(route, "path", None)

            or request.url.path
        )

        record = {

            "event": "HTTP_REQUEST",

            "request_id": request_id,

            "method": request.method,

            "route": path,

            "status_code": status_code,

            "response_start_ms": round(

                elapsed_ms,

                2
            )
        }

        print(

            json.dumps(

                record,

                ensure_ascii=False
            ),

            flush=True
        )


@app.get("/api/system/summary")
async def system_summary(request: Request):

    engine = request.app.state.engine

    counts = {

        "queued": 0,

        "running": 0,

        "succeeded": 0,

        "failed": 0,

        "interrupted": 0
    }

    async with engine.connect() as conn:

        result = await conn.execute(

            select(

                api_jobs.c.status,

                func.count()
            )

            .group_by(api_jobs.c.status)
        )

        for status, count in result.all():

            counts[status] = count

    finished = (

        counts["succeeded"]

        + counts["failed"]
    )

    return {

        "service": "NexusFlow",

        "version": "1.0.0",

        "total_runs": sum(counts.values()),

        "statuses": counts,

        "terminal_success_rate": (

            counts["succeeded"] / finished

            if finished

            else None
        )
    }