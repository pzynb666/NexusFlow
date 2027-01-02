import asyncio
import json

from types import SimpleNamespace

import pytest
import jsonschema

from app.agent.tools import build_local_registry

from app.agent.runtime import AgentRuntime

from app.agent.skills import Skill, SkillRegistry


def build_test_skills(tmp_path):

    path = tmp_path / "SKILL.md"

    path.write_text(
        "使用sum_cents计算金额总和。",
        encoding="utf-8"
    )

    skills = SkillRegistry()

    skills.register(
        Skill(
            name="test",
            description="测试技能",
            path=path,
            allowed_tools=frozenset({
                "sum_cents"
            })
        )
    )

    return skills


class MockGateway:

    def __init__(self):

        self.calls = 0

    async def chat(self, messages, **kwargs):

        self.calls += 1

        if self.calls == 1:

            return SimpleNamespace(
                text="",
                finish_reason="tool_calls",
                tool_calls=[{
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "sum_cents",
                        "arguments": json.dumps({
                            "values": [100, 200]
                        })
                    }
                }]
            )

        observation = json.loads(
            messages[-1]["content"]
        )

        assert observation["result"][
            "total_cents"
        ] == 300

        return SimpleNamespace(
            text="总金额300分",
            finish_reason="stop",
            tool_calls=[]
        )


def test_agent_loop(tmp_path):

    runtime = AgentRuntime(
        MockGateway(),
        build_local_registry(),
        build_test_skills(tmp_path)
    )

    result = asyncio.run(
        runtime.run("计算金额", "test")
    )

    assert result.text == "总金额300分"

    assert result.steps == 2

    assert result.events[0]["status"] == "success"


def test_tool_permission():

    registry = build_local_registry()

    with pytest.raises(PermissionError):

        asyncio.run(
            registry.invoke(
                "sum_cents",
                {"values": [1, 2]},
                allowed=set()
            )
        )


def test_invalid_arguments():

    registry = build_local_registry()

    with pytest.raises(jsonschema.ValidationError):

        asyncio.run(
            registry.invoke(
                "sum_cents",
                {"values": ["invalid"]},
                allowed={"sum_cents"}
            )
        )


def test_step_limit(tmp_path):

    runtime = AgentRuntime(
        MockGateway(),
        build_local_registry(),
        build_test_skills(tmp_path),
        max_steps=1
    )

    with pytest.raises(RuntimeError):

        asyncio.run(
            runtime.run("计算金额", "test")
        )