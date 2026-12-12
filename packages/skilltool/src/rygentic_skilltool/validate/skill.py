"""Checks one skill directory: Claude Code's validation first, then the checks it misses."""

import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.errors import UnparsedFrontmatterError, UnreadableFileError
from rygentic_core.findings import count_level, error
from rygentic_core.frontmatter import parse_markdown

from rygentic_skilltool.validate.body import check_body
from rygentic_skilltool.validate.errors import SkillDirectoryMissingError
from rygentic_skilltool.validate.fields import check_fields

if TYPE_CHECKING:
    from collections.abc import Generator

    from rygentic_core.findings import Finding
    from rygentic_core.frontmatter import MarkdownText
    from rygentic_core.validator import PluginValidator


def directory_name_of(skill_dir: Path) -> str:
    return skill_dir.resolve().name


@contextmanager
def staged_copy(skill_dir: Path) -> Generator[Path]:
    if not skill_dir.is_dir():
        raise SkillDirectoryMissingError(path=skill_dir)

    with tempfile.TemporaryDirectory() as staging:
        skills = Path(staging).joinpath('skills')
        target = skills.joinpath(directory_name_of(skill_dir))
        try:
            shutil.copytree(skill_dir, target, symlinks=True)
        except OSError as problem:
            raise UnreadableFileError(path=skill_dir, reason=str(problem)) from problem

        yield skills


def check_frontmatter(
    skill: MarkdownText, directory_name: str, *, builtin_errored: bool
) -> list[Finding]:
    findings: list[Finding] = []
    if skill.key_problem is not None:
        findings.append(error(skill.key_problem))

    if skill.fields is None:
        return findings

    fields = check_fields(skill.fields, directory_name, builtin_errored=builtin_errored)
    return [*findings, *fields]


def check_skill(skill_dir: Path, *, builtin_errored: bool = False) -> list[Finding]:
    skill_md = skill_dir.joinpath('SKILL.md')
    if not skill_md.is_file():
        return [error(f'{skill_md} not found')]

    try:
        text = skill_md.read_text(encoding='utf-8')
    except OSError as problem:
        raise UnreadableFileError(path=skill_md, reason=str(problem)) from problem
    except UnicodeError:
        return [error(f'{skill_md} is not valid UTF-8')]

    skill = parse_markdown(text)
    if skill.yaml_problem is not None and not builtin_errored:
        raise UnparsedFrontmatterError(path=skill_md, reason=skill.yaml_problem)

    name = directory_name_of(skill_dir)
    return [
        *check_frontmatter(skill, name, builtin_errored=builtin_errored),
        *check_body(skill_dir, text, skill.body),
    ]


async def validate_skill(skill_dir: Path, validator: PluginValidator) -> list[Finding]:
    with staged_copy(skill_dir) as skills:
        builtin = await validator.validate(skills)

    builtin_errored = count_level(builtin, 'error') > 0
    return [*builtin, *check_skill(skill_dir, builtin_errored=builtin_errored)]
