import asyncio
import time

from dataclasses import dataclass

from app.routing.budget import (
    BudgetExceeded,
    estimate_cost
)


@dataclass
class ModelProfile:

    name: str

    gateway: object

    capability: int

    input_price: float

    output_price: float

    input_cap: int

    latency_ema: float = 1.0

    quality_ema: float = 0.7

    supports_tools: bool = True

    supports_structured: bool = True


MIN_CAPABILITY = {
    "planner": 2,
    "researcher": 1,
    "worker": 2,
    "verifier": 2
}


class ModelRouter:

    def __init__(
        self,
        models,
        budget,
        mode="adaptive"
    ):

        self.models = models

        self.budget = budget

        self.mode = mode

        self.history = []

        self.ema_alpha = 0.2

    def estimate(self, model, max_tokens):

        return estimate_cost(
            model.input_cap,
            max_tokens,
            model.input_price,
            model.output_price
        )

    def score(self, model, max_tokens):

        cost = self.estimate(
            model,
            max_tokens
        )

        normalized_cost = (
            cost / max(self.budget.limit, 1)
        )

        normalized_latency = (
            model.latency_ema / 5.0
        )

        failure_risk = (
            1 - model.quality_ema
        )

        return (
            0.5 * normalized_cost
            +
            0.2 * normalized_latency
            +
            0.3 * failure_risk
        )

    def feedback(self, model_name, success):

        model = next(
            item
            for item in self.models
            if item.name == model_name
        )

        value = 1.0 if success else 0.0

        model.quality_ema = (
            self.ema_alpha * value
            +
            (1 - self.ema_alpha)
            * model.quality_ema
        )

    async def chat(
        self,
        role,
        messages,
        **kwargs
    ):

        max_tokens = kwargs.get(
            "max_tokens", 256
        )

        minimum = MIN_CAPABILITY[role]

        eligible = [
            model
            for model in self.models
            if model.capability >= minimum
            and (
                not kwargs.get("tools")
                or model.supports_tools
            )
            and (
                not kwargs.get("response_format")
                or model.supports_structured
            )
        ]

        if self.mode == "adaptive":

            eligible.sort(
                key=lambda model:
                self.score(model, max_tokens)
            )

        elif self.mode == "cheapest":

            eligible.sort(
                key=lambda model:
                self.estimate(model, max_tokens)
            )

        elif self.mode == "strongest":

            eligible.sort(
                key=lambda model:
                -model.capability
            )

        else:

            raise ValueError("未知路由策略")

        selected = None

        reservation = 0

        candidate_scores = {
            model.name: round(
                self.score(model, max_tokens), 4
            )
            for model in eligible
        }

        for model in eligible:

            quote = self.estimate(
                model,
                max_tokens
            )

            if await self.budget.reserve(quote):

                selected = model

                reservation = quote

                break

        if selected is None:

            raise BudgetExceeded(
                f"{role}没有满足能力及预算约束的模型"
            )

        start = time.perf_counter()

        actual = reservation

        status = "error"

        usage_confirmed = False

        try:

            result = await selected.gateway.chat(
                messages,
                **kwargs
            )

            prompt_tokens = getattr(
                result,
                "prompt_tokens",
                None
            )

            completion_tokens = getattr(
                result,
                "completion_tokens",
                None
            )

            if (
                isinstance(prompt_tokens, int)
                and isinstance(completion_tokens, int)
                and prompt_tokens >= 0
                and completion_tokens >= 0
            ):

                actual = estimate_cost(
                    prompt_tokens,
                    completion_tokens,
                    selected.input_price,
                    selected.output_price
                )

                usage_confirmed = True

            status = "success"

            return result

        finally:

            elapsed = time.perf_counter() - start

            selected.latency_ema = (
                self.ema_alpha * elapsed
                +
                (1 - self.ema_alpha)
                * selected.latency_ema
            )

            await asyncio.shield(
                self.budget.settle(
                    reservation,
                    actual
                )
            )

            self.history.append({
                "role": role,
                "model": selected.name,
                "mode": self.mode,
                "cost_microyuan": actual,
                "reserved_microyuan": reservation,
                "usage_confirmed": usage_confirmed,
                "latency_seconds": elapsed,
                "status": status,
                "scores": candidate_scores
            })

    def for_role(self, role):

        return RoutedGateway(
            self,
            role
        )


class RoutedGateway:

    def __init__(self, router, role):

        self.router = router

        self.role = role

    async def chat(self, messages, **kwargs):

        return await self.router.chat(
            self.role,
            messages,
            **kwargs
        )