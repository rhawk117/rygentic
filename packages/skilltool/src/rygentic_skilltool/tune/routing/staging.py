"""Stages stub copies of the tuned skills in a throwaway project."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec

from rygentic_skilltool.tune.errors import UnsafeSkillNameError
from rygentic_skilltool.tune.files import read_utf8
from rygentic_skilltool.tune.library.document import parse_skill_document
from rygentic_skilltool.tune.library.repository import SKILL_FILE

if TYPE_CHECKING:
    from collections.abc import Mapping

    from rygentic_skilltool.tune.domain.values import Skill

STAGED_SKILLS = ('.claude', 'skills')
ROUTING_KEYS = ('disable-model-invocation', 'argument-hint')


def routing_frontmatter(skill: Skill) -> str:
    source = Path(skill.path)
    fields = parse_skill_document(source, read_utf8(source)).read_fields()
    routing = {key: fields[key] for key in ROUTING_KEYS if key in fields}
    if skill.when_to_use:
        routing['when_to_use'] = skill.when_to_use

    if not routing:
        return ''

    return msgspec.yaml.encode(routing).decode()


def render_stub(skill: Skill, description: str) -> str:
    quoted = msgspec.json.encode(description).decode()
    extra = routing_frontmatter(skill)
    header = f'name: {skill.name}\ndescription: {quoted}\n{extra}'
    return f'---\n{header}---\n# {skill.name}\n'


@dataclass(slots=True, kw_only=True, frozen=True)
class StubProject:
    root: Path
    skills: tuple[Skill, ...]

    @property
    def skills_root(self) -> Path:
        return self.root.joinpath(*STAGED_SKILLS).resolve()

    @property
    def team(self) -> frozenset[str]:
        return frozenset(skill.name for skill in self.skills)

    def stub_path(self, skill: Skill) -> Path:
        target = self.skills_root.joinpath(skill.name, SKILL_FILE).resolve()
        if not target.is_relative_to(self.skills_root):
            raise UnsafeSkillNameError(name=skill.name)

        return target

    def stage(self, descriptions: Mapping[str, str]) -> None:
        for skill in self.skills:
            target = self.stub_path(skill)
            target.parent.mkdir(parents=True)
            stub = render_stub(skill, descriptions[skill.name])
            target.write_text(stub, encoding='utf-8')
