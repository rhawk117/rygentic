"""Checks the frontmatter fields of a SKILL.md beyond what Claude Code validates."""

import re
from itertools import chain
from typing import TYPE_CHECKING

import msgspec
from msgspec import UNSET, UnsetType
from rygentic_core.findings import decode_problem, error, warning

from rygentic_skilltool.validate.tools import check_tool_list, check_tool_string

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

KNOWN_KEYS = frozenset({
    'name',
    'description',
    'allowed-tools',
    'disable-model-invocation',
    'user-invocable',
    'argument-hint',
    'when_to_use',
    'arguments',
    'paths',
    'shell',
    'context',
    'agent',
    'background',
    'hooks',
    'effort',
    'model',
    'disallowed-tools',
    'license',
    'compatibility',
    'metadata',
})
NAME_MAX = 64
DESCRIPTION_MAX = 1024
LISTING_MAX = 1536
COMPATIBILITY_MAX = 500
NAME_PATTERN = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
TRUE_VALUES = frozenset({'true', 'yes', 'on', '1'})
FALSE_VALUES = frozenset({'false', 'no', 'off', '0'})


class SkillFrontmatter(msgspec.Struct, rename='kebab', frozen=True, kw_only=True):
    name: str | None = None
    description: str | None = None
    when_to_use: str | None = msgspec.field(name='when_to_use', default=None)
    license: str | UnsetType = UNSET
    compatibility: str | UnsetType = UNSET
    argument_hint: str | UnsetType = UNSET
    metadata: dict[str, str] | str | UnsetType = UNSET
    allowed_tools: str | list[str] | UnsetType = UNSET
    disable_model_invocation: bool | int | str | UnsetType = UNSET
    user_invocable: bool | int | str | UnsetType = UNSET


def check_fields(
    fields: dict[str, object],
    directory_name: str,
    *,
    builtin_errored: bool,
) -> list[Finding]:
    unknown = check_unknown_keys(fields)
    try:
        frontmatter = msgspec.convert(fields, SkillFrontmatter)
    except msgspec.ValidationError as problem:
        return [*unknown, *decode_problem(problem, builtin_errored=builtin_errored)]

    findings = chain(
        unknown,
        check_name(frontmatter, directory_name),
        check_description(frontmatter),
        check_optional_strings(frontmatter),
        check_invocation(frontmatter),
        check_allowed_tools(frontmatter),
    )

    return list(findings)


def check_unknown_keys(fields: dict[str, object]) -> list[Finding]:
    return [error(f'unknown frontmatter field {key!r}') for key in fields if key not in KNOWN_KEYS]


def check_name(frontmatter: SkillFrontmatter, directory_name: str) -> list[Finding]:
    if frontmatter.name is None:
        return [warning('name is missing; Claude Code falls back to the directory name')]

    return check_name_value(frontmatter.name, directory_name)


def check_name_value(name: str, directory_name: str) -> list[Finding]:
    if not name.strip():
        return [error('name must not be empty')]

    if len(name) > NAME_MAX or not NAME_PATTERN.fullmatch(name):
        return [
            error(
                f'name {name!r} must be 1 to {NAME_MAX} chars of lowercase letters, digits, '
                'and single hyphens, without leading or trailing hyphens'
            )
        ]

    if name != directory_name:
        return [error(f'name {name!r} must equal the directory name {directory_name!r}')]

    return []


def check_description(frontmatter: SkillFrontmatter) -> list[Finding]:
    if (description := frontmatter.description) is None:
        return []

    if not description.strip():
        return [error('description must not be empty')]

    findings: list[Finding] = []
    if len(description) > DESCRIPTION_MAX:
        findings.append(
            error(f'description is {len(description)} chars; the limit is {DESCRIPTION_MAX}')
        )

    listing_length = len(description) + len(frontmatter.when_to_use or '')
    if listing_length > LISTING_MAX:
        findings.append(
            warning(
                f'description and when_to_use total {listing_length} chars; '
                f'Claude Code truncates the skill listing at {LISTING_MAX}'
            )
        )

    return findings


def check_optional_strings(frontmatter: SkillFrontmatter) -> list[Finding]:
    findings = chain(
        optional_string('license', frontmatter.license, None),
        optional_string('compatibility', frontmatter.compatibility, COMPATIBILITY_MAX),
        optional_string('argument-hint', frontmatter.argument_hint, None),
    )
    return list(findings)


def optional_string(key: str, value: str | UnsetType, max_length: int | None) -> list[Finding]:
    if isinstance(value, UnsetType):
        return []

    if not value.strip():
        return [error(f'{key} must not be empty when provided')]

    value_length = len(value)
    if max_length is not None and value_length > max_length:
        return [error(f'{key} is {value_length} chars; the limit is {max_length}')]

    return []


def as_flag(value: object) -> bool | None:
    text = str(value).lower()
    if text in TRUE_VALUES:
        return True

    if text in FALSE_VALUES:
        return False

    return None


def check_invocation(frontmatter: SkillFrontmatter) -> list[Finding]:
    written = {
        'disable-model-invocation': frontmatter.disable_model_invocation,
        'user-invocable': frontmatter.user_invocable,
    }
    flags = {
        key: as_flag(value) for key, value in written.items() if not isinstance(value, UnsetType)
    }
    findings = [
        error(f'{key} must be true or false (or yes, no, on, off, 1, 0), got {written[key]!r}')
        for key, flag in flags.items()
        if flag is None
    ]
    human_only = flags.get('disable-model-invocation') is True
    if human_only and flags.get('user-invocable') is False:
        findings.append(
            error(
                'disable-model-invocation: true with user-invocable: false leaves the skill '
                'neither user-invocable nor model-invocable'
            )
        )

    if human_only and isinstance(frontmatter.argument_hint, UnsetType):
        findings.append(
            warning('human-only skill has no argument-hint for the slash-command picker')
        )

    return findings


def check_allowed_tools(frontmatter: SkillFrontmatter) -> list[Finding]:
    value = frontmatter.allowed_tools
    if isinstance(value, str):
        return check_tool_string(value)

    if isinstance(value, list):
        return check_tool_list(value)

    return []
