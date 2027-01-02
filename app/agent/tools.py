import asyncio
import json

from dataclasses import dataclass

from typing import Callable

import jsonschema


@dataclass
class ToolSpec:

    name: str

    description: str

    schema: dict

    handler: Callable


class ToolRegistry:

    def __init__(self):

        self._tools = {}

    def register(self, tool: ToolSpec):

        if tool.name in self._tools:

            raise ValueError("工具名称重复")

        jsonschema.Draft202012Validator.check_schema(
            tool.schema
        )

        self._tools[tool.name] = tool

    def schemas(self, allowed):

        result = []

        for name in sorted(allowed):

            tool = self._tools[name]

            result.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.schema
                }
            })

        return result

    async def invoke(
        self,
        name,
        arguments,
        allowed,
        timeout=10
    ):

        if name not in allowed:

            raise PermissionError(
                f"禁止调用工具: {name}"
            )

        if name not in self._tools:

            raise ValueError("工具不存在")

        tool = self._tools[name]

        jsonschema.validate(
            instance=arguments,
            schema=tool.schema
        )

        result = await asyncio.wait_for(
            tool.handler(**arguments),
            timeout=timeout
        )

        serialized = json.dumps(
            result,
            ensure_ascii=False
        )

        if len(serialized) > 8000:

            raise ValueError("工具返回内容过长")

        return result


async def sum_cents(values):

    return {
        "total_cents": sum(values)
    }


def build_local_registry():

    registry = ToolRegistry()

    registry.register(
        ToolSpec(
            name="sum_cents",
            description="计算整数金额的总和，单位为分",
            schema={
                "type": "object",
                "properties": {
                    "values": {
                        "type": "array",
                        "items": {
                            "type": "integer"
                        },
                        "maxItems": 1000
                    }
                },
                "required": ["values"],
                "additionalProperties": False
            },
            handler=sum_cents
        )
    )

    return registry