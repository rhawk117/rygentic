"""Checks the frontmatter of a rule, of which Claude Code reads only `paths`."""

from typing import TYPE_CHECKING

import msgspec
from msgspec import UNSET, UnsetType
from rygentic_core.findings import error

from rygentic_ruletool.globs import check_patterns, split_outside_braces

if TYPE_CHECKING:
    from rygentic_core.findings import Finding
    from rygentic_core.frontmatter import MarkdownText

type Paths = str | list[str] | None


class RuleFields(msgspec.Struct, frozen=True, kw_only=True):
    paths: Paths | UnsetType = UNSET


def list_patterns(paths: Paths) -> list[str]:
    items = split_outside_braces(paths) if isinstance(paths, str) else paths or []
    return list(filter(None, map(str.strip, items)))


def check_paths(paths: Paths) -> list[Finding]:
    patterns = list_patterns(paths)
    if not patterns:
        return [error('paths is empty; omit the key for a rule that always loads')]

    return check_patterns(patterns)


def check_fields(rule: MarkdownText) -> list[Finding]:
    try:
        fields = msgspec.convert(rule.fields or {}, RuleFields)
    except msgspec.ValidationError as problem:
        return [error(str(problem))]

    if isinstance(fields.paths, UnsetType):
        return []

    return check_paths(fields.paths)


def check_frontmatter(rule: MarkdownText) -> list[Finding]:
    if rule.yaml_problem is not None:
        return [
            error(
                f'frontmatter is not valid YAML ({rule.yaml_problem}); '
                'Claude Code ignores it and loads the rule as if it had no paths'
            )
        ]

    if rule.key_problem is not None:
        return [error(rule.key_problem), *check_fields(rule)]

    return check_fields(rule)
