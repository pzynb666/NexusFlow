import json


def expected_result(orders, paid_cents):

    expected_cents = sum(orders)

    return {
        "expected_cents": expected_cents,

        "paid_cents": paid_cents,

        "difference_cents": (
            expected_cents - paid_cents
        ),

        "matched": (
            expected_cents == paid_cents
        )
    }


def evaluate_result(final, orders, paid_cents):

    expected = expected_result(
        orders,
        paid_cents
    )

    if not final.get("success"):

        return {
            "passed": False,
            "reason": "工作流执行失败",
            "expected": expected,
            "actual": None
        }

    report = final.get("report") or {}

    answer = report.get("answer")

    try:

        actual = (
            json.loads(answer)
            if isinstance(answer, str)
            else answer
        )

    except (TypeError, ValueError):

        return {
            "passed": False,
            "reason": "报告不是合法JSON",
            "expected": expected,
            "actual": None
        }

    matched = (

        isinstance(actual, dict)

        and all(
            type(actual.get(key)) is type(value)

            and actual.get(key) == value

            for key, value in expected.items()
        )
    )

    observations = report.get(
        "observations",
        []
    )

    successful_tools = {

        item.get("tool")

        for item in observations

        if item.get("ok") is True
    }

    required_tools = {
        "sum_cents",
        "mcp_difference"
    }

    evidence_passed = (
        required_tools.issubset(successful_tools)
    )

    passed = matched and evidence_passed

    return {
        "passed": passed,

        "reason": (
            "正确答案与执行证据验证通过"
            if passed
            else "计算结果错误或缺少执行证据"
        ),

        "expected": expected,

        "actual": actual
    }