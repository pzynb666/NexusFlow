import copy

import pytest

from pydantic import ValidationError

from app.multi_agent.contracts import (
    TaskPlan,
    validate_plan
)

from experiments.day06_multi_agent.demo import (
    SAMPLE_PLAN
)


def test_valid_plan():

    plan = TaskPlan.model_validate(
        SAMPLE_PLAN
    )

    graph = validate_plan(plan)

    order = graph.topological_order()

    assert len(order) == 5

    assert order.index("T4") < order.index("T5")


def test_invalid_action():

    data = copy.deepcopy(SAMPLE_PLAN)

    data["tasks"][0]["action"] = "unknown"

    with pytest.raises(ValidationError):

        TaskPlan.model_validate(data)


def test_missing_dependency():

    data = copy.deepcopy(SAMPLE_PLAN)

    data["tasks"][3]["depends_on"] = ["T1"]

    with pytest.raises(ValueError):

        validate_plan(
            TaskPlan.model_validate(data)
        )


def test_cycle():

    data = copy.deepcopy(SAMPLE_PLAN)

    data["tasks"][0]["depends_on"] = ["T5"]

    with pytest.raises(ValueError):

        validate_plan(
            TaskPlan.model_validate(data)
        )