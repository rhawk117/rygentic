"""The rules for a skill's name and for overwriting its file."""

import string
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.errors import (
    InvalidSkillNameError,
    RewriteMismatchError,
    StaleSkillError,
)

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.values import Skill
    from rygentic_skilltool.tune.library.document import Fields

SKILL_NAME_CHARACTERS = frozenset(string.ascii_lowercase + string.digits + '-')


@dataclass(slots=True, kw_only=True, frozen=True)
class SkillNamePolicy:
    name: str

    @property
    def is_valid(self) -> bool:
        allowed = SKILL_NAME_CHARACTERS.issuperset(self.name)
        return bool(self.name) and allowed and not self.name.startswith('-')

    def get_name_problem(self) -> InvalidSkillNameError | None:
        if self.is_valid:
            return None

        return InvalidSkillNameError(name=self.name)


def without_description(fields: Fields) -> Fields:
    return {key: value for key, value in fields.items() if key != 'description'}


@dataclass(slots=True, kw_only=True, frozen=True)
class Rewrite:
    skill: Skill
    description: str
    before: Fields
    after: Fields

    @property
    def path(self) -> Path:
        return Path(self.skill.path)


@dataclass(slots=True, kw_only=True, frozen=True)
class RewritePolicy:
    rewrite: Rewrite

    @property
    def is_stale(self) -> bool:
        current = str(self.rewrite.before.get('description', '')).strip()
        return current != self.rewrite.skill.description

    @property
    def keeps_description(self) -> bool:
        return self.rewrite.after.get('description') == self.rewrite.description

    @property
    def keeps_other_fields(self) -> bool:
        before = without_description(self.rewrite.before)
        return without_description(self.rewrite.after) == before

    def get_rewrite_problem(self) -> StaleSkillError | RewriteMismatchError | None:
        path = self.rewrite.path
        if self.is_stale:
            return StaleSkillError(path=path)

        if not self.keeps_description:
            return RewriteMismatchError(
                path=path,
                reason='the description would not read back intact',
            )

        if not self.keeps_other_fields:
            return RewriteMismatchError(
                path=path,
                reason='other frontmatter keys would change',
            )

        return None
