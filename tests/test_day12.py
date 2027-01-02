import asyncio

import pytest

from app.routing.budget import BudgetManager

from app.evaluation.evaluator import (
    expected_result,
    evaluate_result
)

from experiments.day12_benchmark.benchmark import (
    percentile,
    run_trial
)


def test_expected_result():

    result = expected_result(
        [10000, 14000],
        22000
    )

    assert result == {

        "expected_cents": 24000,

        "paid_cents": 22000,

        "difference_cents": 2000,

        "matched": False
    }


def test_matched_payment():

    result = expected_result(
        [10000, 14000],
        24000
    )

    assert result["matched"] is True

    assert result["difference_cents"] == 0


def test_wrong_agent_answer():

    final = {
        "success": True,

        "report": {

            "answer": {

                "expected_cents": 24000,

                "paid_cents": 22000,

                "difference_cents": 9999,

                "matched": False
            }
        }
    }

    result = evaluate_result(
        final,
        [10000, 14000],
        22000
    )

    assert result["passed"] is False


def test_p95():

    values = list(range(1, 21))

    assert percentile(values, 0.95) == 19


@pytest.mark.asyncio
async def test_concurrent_budget():

    budget = BudgetManager(100)

    approved = await asyncio.gather(

        budget.reserve(40),

        budget.reserve(40),

        budget.reserve(40)
    )

    assert sum(approved) == 2

    assert budget.reserved == 80

    assert budget.remaining == 20

    await budget.settle(40, 30)

    assert budget.spent == 30

    assert budget.reserved == 40

    assert budget.remaining == 30

    await budget.settle(40, 20)

    assert budget.spent == 50

    assert budget.reserved == 0

    assert budget.remaining == 50


@pytest.mark.asyncio
async def test_local_recovery():

    full = await run_trial(
        "full",
        trial_id=1
    )

    local = await run_trial(
        "local",
        trial_id=1
    )

    assert full["success"]

    assert local["success"]

    assert full["correct"]

    assert local["correct"]

    assert full["task_executions"] == 9

    assert local["task_executions"] == 6

    assert local["reused_tasks"] == 3

    assert (
        local["model_calls"]
        < full["model_calls"]
    )