import json

from app.multi_agent.contracts import (
    TaskPlan,
    ReviewResult,
    validate_plan
)


def schema_format(model):

    return {
        "type": "json_schema",
        "json_schema": {
            "name": model.__name__,
            "schema": model.model_json_schema()
        }
    }


class PlannerAgent:

    def __init__(self, gateway):

        self.gateway = gateway

    async def plan(self, request, feedback=""):

        response = await self.gateway.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你是任务规划智能体。"
                        "生成合法的订单对账DAG。"
                        "必须包含read_orders、"
                        "read_payments、research_rules、"
                        "reconcile、report各一次。"
                        "reconcile直接依赖前三个任务。"
                        "report直接依赖reconcile。"
                        "depends_on使用任务ID。"
                    )
                },
                {
                    "role": "user",
                    "content": json.dumps({
                        "request": request,
                        "feedback": feedback
                    }, ensure_ascii=False)
                }
            ],
            temperature=0,
            max_tokens=700,
            response_format=schema_format(
                TaskPlan
            )
        )

        plan = TaskPlan.model_validate_json(
            response.text
        )

        validate_plan(plan)

        return plan


class ResearcherAgent:

    def __init__(self, gateway):

        self.gateway = gateway

    async def research(self):

        rule = (
            "使用整数分表示金额。"
            "差额等于应付金额减去实付金额。"
            "差额为零表示一致。"
        )

        response = await self.gateway.chat([
            {
                "role": "system",
                "content": "你是业务规则分析智能体。"
            },
            {
                "role": "user",
                "content": rule
            }
        ])

        return {
            "rule": rule,
            "tolerance_cents": 0,
            "summary": response.text
        }


class WorkerAgent:

    def __init__(self, runtime):

        self.runtime = runtime

    async def reconcile(self, orders, paid_cents):

        result = await self.runtime.run(
            query=json.dumps({
                "orders": orders,
                "paid_cents": paid_cents
            }),
            skill_name="reconciliation"
        )

        return {
            "answer": result.text,
            "events": result.events,
            "observations": result.observations
        }


def evidence_valid(report, orders, paid_cents):

    expected = sum(orders)

    correct = {
        "expected_cents": expected,
        "paid_cents": paid_cents,
        "difference_cents": expected - paid_cents,
        "matched": expected == paid_cents
    }

    observations = report.get(
        "observations", []
    )

    sum_ok = any(
        item.get("tool") == "sum_cents"
        and item.get("ok")
        and isinstance(item.get("result"), dict)
        and item["result"].get(
            "total_cents"
        ) == expected
        for item in observations
    )

    difference_ok = any(
        item.get("tool") == "mcp_difference"
        and item.get("ok")
        and isinstance(item.get("result"), dict)
        and all(
            item["result"].get(key) == value
            for key, value in correct.items()
        )
        for item in observations
    )

    return sum_ok and difference_ok


class VerifierAgent:

    def __init__(self, gateway):

        self.gateway = gateway

    async def verify(
        self,
        report,
        orders,
        paid_cents
    ):

        if not evidence_valid(
            report,
            orders,
            paid_cents
        ):

            return ReviewResult(
                passed=False,
                reason="工具执行证据不正确"
            )

        response = await self.gateway.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你是任务验收智能体。"
                        "检查最终回答是否与工具结果一致。"
                    )
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        report,
                        ensure_ascii=False
                    )
                }
            ],
            temperature=0,
            response_format=schema_format(
                ReviewResult
            )
        )

        return ReviewResult.model_validate_json(
            response.text
        )