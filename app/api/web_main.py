from pathlib import Path

from fastapi import (
    Request,
    HTTPException,
    Query
)

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy import select

from app.api.observed_main import app

from app.persistence.run_store import api_jobs
from app.persistence.store import PostgresRunStore


ROOT = Path(__file__).resolve().parents[2]

FRONTEND = ROOT / "frontend" / "nexusflow_console"


@app.get("/", include_in_schema=False)
async def index():

    return FileResponse(
        FRONTEND / "index.html"
    )


@app.get("/api/runs")
async def list_runs(

    request: Request,

    limit: int = Query(
        default=30,
        ge=1,
        le=200
    )
):

    engine = request.app.state.engine

    async with engine.connect() as conn:

        result = await conn.execute(

            select(
                api_jobs.c.run_id,
                api_jobs.c.status,
                api_jobs.c.claims,
                api_jobs.c.payload,
                api_jobs.c.created_at
            )

            .order_by(
                api_jobs.c.created_at.desc(),
                api_jobs.c.run_id.desc()
            )

            .limit(limit)
        )

        return [

            {
                "run_id": row["run_id"],

                "status": row["status"],

                "claims": row["claims"],

                "goal": row["payload"]["goal"],

                "mode": row["payload"]["mode"],

                "created_at": (
                    row["created_at"].isoformat()
                )
            }

            for row in result.mappings()
        ]


@app.get("/api/runs/{run_id}/graph")
async def get_graph(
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

    store = PostgresRunStore(
        request.app.state.engine,
        run_id
    )

    row = await store.load_run()

    if row is None:

        return {
            "phase": None,
            "nodes": [],
            "edges": []
        }

    state = row["state"]

    plan = state.get("plan") or {}

    task_states = state.get("task_states") or {}

    receipts = await store.load_receipts()

    nodes = []
    edges = []

    for task in plan.get("tasks", []):

        task_id = task["task_id"]

        last_status = task_states.get(
            task_id,
            "unknown"
        )

        if task_id in receipts:

            status = "saved"

        elif row["phase"] == "execute":

            status = "pending"

        else:

            status = last_status

        nodes.append({

            "id": task_id,

            "action": task["action"],

            "status": status,

            "last_status": last_status,

            "saved": task_id in receipts,

            "depends_on": task["depends_on"]
        })

        for dependency in task["depends_on"]:

            edges.append({

                "source": dependency,

                "target": task_id
            })

    return {

        "phase": row["phase"],

        "revision": row["revision"],

        "nodes": nodes,

        "edges": edges
    }


app.mount(

    "/static",

    StaticFiles(directory=FRONTEND),

    name="static"
)