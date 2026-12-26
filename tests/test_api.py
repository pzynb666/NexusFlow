
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def make_contract():
    return {
        "task_id": "T001",
        "goal": "分析订单数据",
        "budget_microusd": 100000,
        "acceptance_checks": ["report_exists"]
    }


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_valid_contract():
    response = client.post(
        "/api/v1/contracts/validate",
        json=make_contract()
    )

    assert response.status_code == 200
    assert response.json()["task_id"] == "T001"
    assert response.json()["depends_on"] == []


def test_invalid_budget():
    contract = make_contract()
    contract["budget_microusd"] = -1

    response = client.post(
        "/api/v1/contracts/validate",
        json=contract
    )

    assert response.status_code == 422


def test_unknown_field():
    contract = make_contract()
    contract["unknown_field"] = True

    response = client.post(
        "/api/v1/contracts/validate",
        json=contract
    )

    assert response.status_code == 422
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def make_contract():
    return {
        "task_id": "T001",
        "goal": "分析订单数据",
        "budget_microusd": 100000,
        "acceptance_checks": ["report_exists"]
    }


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_valid_contract():
    response = client.post(
        "/api/v1/contracts/validate",
        json=make_contract()
    )

    assert response.status_code == 200
    assert response.json()["task_id"] == "T001"
    assert response.json()["depends_on"] == []


def test_invalid_budget():
    contract = make_contract()
    contract["budget_microusd"] = -1

    response = client.post(
        "/api/v1/contracts/validate",
        json=contract
    )

    assert response.status_code == 422


def test_unknown_field():
    contract = make_contract()
    contract["unknown_field"] = True

    response = client.post(
        "/api/v1/contracts/validate",
        json=contract
    )

    assert response.status_code == 422