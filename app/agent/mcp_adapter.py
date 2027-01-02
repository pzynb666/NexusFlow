import sys
import json

from contextlib import asynccontextmanager

from mcp import Client, StdioServerParameters

from app.agent.tools import ToolSpec


@asynccontextmanager
async def connect_accounting_mcp():

    params = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "app.agent.mcp_server"
        ]
    )

    async with Client(params) as client:

        yield client


def normalize_difference(payload, depth=0):

    if depth > 6:

        raise ValueError("MCP返回数据嵌套过深")

    # 情况1：JSON字符串

    if isinstance(payload, str):

        return normalize_difference(
            json.loads(payload),
            depth + 1
        )

    # 情况2：MCP content列表

    if isinstance(payload, list):

        candidates = []

        for block in payload:

            if isinstance(block, dict):

                content = block.get("text")

            else:

                content = getattr(
                    block,
                    "text",
                    None
                )

            if content is not None:

                try:

                    candidates.append(
                        normalize_difference(
                            content,
                            depth + 1
                        )
                    )

                except (ValueError, TypeError):

                    continue

        if not candidates:

            raise ValueError(
                "MCP content中未找到有效结果"
            )

        if any(
            item != candidates[0]
            for item in candidates
        ):

            raise ValueError(
                "MCP返回了相互冲突的结果"
            )

        return candidates[0]

    if not isinstance(payload, dict):

        raise ValueError("MCP返回结构不正确")

    required = (
        "expected_cents",
        "paid_cents",
        "difference_cents",
        "matched"
    )

    # 情况3：已经是标准字典

    if all(key in payload for key in required):

        for key in required[:3]:

            if type(payload[key]) is not int:

                raise ValueError(
                    f"{key}必须为整数"
                )

        if type(payload["matched"]) is not bool:

            raise ValueError(
                "matched必须为布尔值"
            )

        return {
            key: payload[key]
            for key in required
        }

    # 情况4：额外的result包装

    if "result" in payload:

        return normalize_difference(
            payload["result"],
            depth + 1
        )

    # 情况5：额外的content包装
    # 这正是你此次遇到的问题

    if "content" in payload:

        return normalize_difference(
            payload["content"],
            depth + 1
        )

    raise ValueError(
        f"无法解析MCP返回结构: {payload}"
    )


async def register_mcp_tools(
    registry,
    client
):

    response = await client.list_tools()

    tool = next(
        item
        for item in response.tools
        if item.name == "difference_cents"
    )

    async def call_difference(
        expected_cents,
        paid_cents
    ):

        result = await client.call_tool(
            "difference_cents",
            {
                "expected_cents": expected_cents,
                "paid_cents": paid_cents
            }
        )

        if result.is_error:

            raise RuntimeError(
                "MCP工具执行失败"
            )

        if result.structured_content is not None:

            return normalize_difference(
                result.structured_content
            )

        return normalize_difference(
            result.content
        )

    registry.register(
        ToolSpec(
            name="mcp_difference",
            description=(
                tool.description
                or "计算金额差额"
            ),
            schema=tool.input_schema,
            handler=call_difference
        )
    )