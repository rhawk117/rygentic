"""Finds skill files on disk and plans the write that replaces a description."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from rygentic_skilltool.tune.domain.values import Skill
from rygentic_skilltool.tune.errors import (
    DuplicateSkillError,
    MissingFrontmatterError,
    RewriteMismatchError,
)
from rygentic_skilltool.tune.files import read_utf8, write_atomically
from rygentic_skilltool.tune.library.document import parse_skill_document
from rygentic_skilltool.tune.library.policy import Rewrite, RewritePolicy

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_skilltool.tune.library.document import Fields, SkillDocument

SKILL_FILE = 'SKILL.md'


@runtime_checkable
class PendingWrite(Protocol):
    def commit(self) -> None: ...


@runtime_checkable
class SkillRepository(Protocol):
    def discover(self, locations: Sequence[Path]) -> tuple[Skill, ...]: ...

    def plan_write(self, skill: Skill, description: str) -> PendingWrite: ...


def read_skill(path: Path) -> Skill:
    document = parse_skill_document(path, read_utf8(path))
    frontmatter = document.read_frontmatter()
    return Skill(
        name=frontmatter.name,
        path=str(path.resolve()),
        description=frontmatter.description.strip(),
        when_to_use=frontmatter.when_to_use.strip(),
    )


def skill_paths_at(location: Path) -> list[Path]:
    if not location.is_dir():
        return [location]

    skill_file = location.joinpath(SKILL_FILE)
    if skill_file.is_file():
        return [skill_file]

    return sorted(location.glob(f'*/{SKILL_FILE}'))


def read_rewritten_fields(rewritten: SkillDocument) -> Fields:
    try:
        return rewritten.read_fields()
    except MissingFrontmatterError as problem:
        raise RewriteMismatchError(
            path=rewritten.path,
            reason='the frontmatter would no longer be valid YAML',
        ) from problem


def find_duplicate(names: Sequence[str]) -> str | None:
    return next((name for name, count in Counter(names).items() if count > 1), None)


@dataclass(slots=True, kw_only=True, frozen=True)
class PlannedWrite:
    path: Path
    content: str

    def commit(self) -> None:
        write_atomically(self.path, self.content.encode('utf-8'))


@dataclass(slots=True, kw_only=True, frozen=True)
class FileSkillRepository:
    def discover(self, locations: Sequence[Path]) -> tuple[Skill, ...]:
        paths = [path for location in locations for path in skill_paths_at(location)]
        skills = tuple(map(read_skill, paths))
        duplicate = find_duplicate([skill.name for skill in skills])
        if duplicate is not None:
            raise DuplicateSkillError(name=duplicate)

        return skills

    def plan_write(self, skill: Skill, description: str) -> PlannedWrite:
        path = Path(skill.path)
        document = parse_skill_document(path, read_utf8(path))
        rewritten = document.with_description(description)
        rewrite = Rewrite(
            skill=skill,
            description=description,
            before=document.read_fields(),
            after=read_rewritten_fields(rewritten),
        )
        if problem := RewritePolicy(rewrite=rewrite).get_rewrite_problem():
            raise problem

        return PlannedWrite(path=path, content=rewritten.render())
