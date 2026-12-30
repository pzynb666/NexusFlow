import asyncio

import pytest

from types import SimpleNamespace

from app.routing.budget import (
    BudgetManager,
    BudgetExceeded,
    estimate_cost
)

from app.routing.router import (
    ModelRouter,
    ModelProfile
)


def test_cost_calculation():

    cost = estimate_cost(
        1000,
        500,
        2,
        8
    )

    assert cost == 6000


def test_budget_reservation():

    async def run():

        budget = BudgetManager(100)

        assert await budget.reserve(70)

        assert not await budget.reserve(60)

        await budget.settle(70, 50)

        assert budget.spent == 50

        assert budget.reserved == 0

        assert budget.remaining == 50

    asyncio.run(run())


def test_concurrent_budget():

    async def run():

        budget = BudgetManager(100)

        results = await asyncio.gather(
            budget.reserve(60),
            budget.reserve(60)
        )

        assert sum(results) == 1

        assert budget.reserved == 60

    asyncio.run(run())


def test_insufficient_budget():

    async def run():

        router = ModelRouter(
            models=[
                ModelProfile(
                    name="expensive",
                    gateway=None,
                    capability=2,
                    input_price=10,
                    output_price=10,
                    input_cap=4096
                )
            ],
            budget=BudgetManager(100)
        )

        with pytest.raises(BudgetExceeded):

            await router.chat(
                "planner",
                []
            )

    asyncio.run(run())


def test_quality_feedback():

    model = ModelProfile(
        name="test",
        gateway=None,
        capability=2,
        input_price=1,
        output_price=1,
        input_cap=4096,
        quality_ema=0.8
    )

    router = ModelRouter(
        [model],
        BudgetManager(100000)
    )

    router.feedback(
        "test",
        False
    )

    assert model.quality_ema == pytest.approx(
        0.64
    )


def test_usage_settlement():

    class FakeModel:

        async def chat(self, messages, **kwargs):

            return SimpleNamespace(
                text="ok",
                prompt_tokens=10,
                completion_tokens=5
            )

    async def run():

        budget = BudgetManager(100000)

        router = ModelRouter(
            [
                ModelProfile(
                    name="test",
                    gateway=FakeModel(),
                    capability=2,
                    input_price=2,
                    output_price=8,
                    input_cap=4096
                )
            ],
            budget
        )

        await router.chat(
            "planner",
            []
        )

        assert budget.spent == 60

        assert budget.reserved == 0

    asyncio.run(run())