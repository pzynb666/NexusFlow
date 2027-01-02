from dataclasses import dataclass

from pathlib import Path


@dataclass(frozen=True)
class Skill:

    name: str

    description: str

    path: Path

    allowed_tools: frozenset[str]


class SkillRegistry:

    def __init__(self):

        self._skills = {}

    def register(self, skill):

        if skill.name in self._skills:

            raise ValueError("技能名称重复")

        self._skills[skill.name] = skill

    def catalog(self):

        return [
            {
                "name": skill.name,
                "description": skill.description
            }
            for skill in self._skills.values()
        ]

    def load(self, name):

        skill = self._skills[name]

        instructions = skill.path.read_text(
            encoding="utf-8"
        )

        if len(instructions) > 12000:

            raise ValueError("技能内容过长")

        return skill, instructions


def build_skill_registry():

    registry = SkillRegistry()

    project_root = Path(
        __file__
    ).resolve().parents[2]

    registry.register(
        Skill(
            name="reconciliation",
            description="核对订单金额与支付金额",
            path=(
                project_root
                / "skills"
                / "reconciliation"
                / "SKILL.md"
            ),
            allowed_tools=frozenset({
                "sum_cents",
                "mcp_difference"
            })
        )
    )

    return registry