
from fastapi import FastAPI

from app.core.contracts import TaskContract


app = FastAPI(
    title="NexusFlow",
    version="0.1.0",
    description=(
        "Budget-aware multi-agent system "
        "with dynamic task graphs"
    )
)


@app.get("/")
def root():
    """系统基本信息。"""

    return {
        "name": "NexusFlow",
        "version": "0.1.0",
        "status": "running"
    }


@app.get("/health")
def health_check():
    """基础健康检查。"""

    return {
        "status": "ok"
    }


@app.post(
    "/api/v1/contracts/validate",
    response_model=TaskContract
)
def validate_contract(contract: TaskContract):
    """校验任务契约格式。"""

    return contract