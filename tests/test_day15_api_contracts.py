import pytest

from pydantic import ValidationError

from app.api.schemas import RunRequest

from app.evaluation.evaluator import evaluate_result


def test_valid_request():

    request = RunRequest(

        goal="订单对账",

        orders=[10000, 14000],

        paid_cents=22000,

        budget_microyuan=100000,

        mode="mock"
    )

    assert request.mode == "mock"

    assert request.orders == [10000, 14000]

    assert request.fault == "none"


@pytest.mark.parametrize(

    "invalid_data",

    [

        {"orders": []},

        {"orders": [-100, 100]},

        {"orders": ["100"]},

        {"paid_cents": -100},

        {"budget_microyuan": 0},

        {"budget_microyuan": -1},

        {"mode": "unknown-model"},

        {

            "mode": "live",

            "fault": "crash_once"
        }
    ]
)
def test_invalid_requests(invalid_data):

    with pytest.raises(ValidationError):

        RunRequest.model_validate(invalid_data)


def test_correct_answer_with_evidence():

    final = {

        "success": True,

        "report": {

            "answer": {

                "expected_cents": 24000,

                "paid_cents": 22000,

                "difference_cents": 2000,

                "matched": False
            },

            "observations": [

                {
                    "tool": "sum_cents",

                    "ok": True
                },

                {
                    "tool": "mcp_difference",

                    "ok": True
                }
            ]
        }
    }

    result = evaluate_result(

        final,

        [10000, 14000],

        22000
    )

    assert result["passed"] is True


def test_correct_answer_without_evidence():

    final = {

        "success": True,

        "report": {

            "answer": {

                "expected_cents": 24000,

                "paid_cents": 22000,

                "difference_cents": 2000,

                "matched": False
            },

            "observations": []
        }
    }

    result = evaluate_result(

        final,

        [10000, 14000],

        22000
    )

    assert result["passed"] is False