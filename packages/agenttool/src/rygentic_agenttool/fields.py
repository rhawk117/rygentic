"""Checks the frontmatter of an agent file."""

import re
from typing import TYPE_CHECKING

import msgspec
from msgspec import UNSET, UnsetType
from rygentic_core.findings import decode_problem, error, warning

from rygentic_agenttool.tools import is_known_tool, tool_entries, tool_name

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_core.findings import Finding
    from rygentic_core.frontmatter import Fields

    from rygentic_agenttool.text import AgentText

KNOWN_KEYS = frozenset({
    'name',
    'description',
    'tools',
    'disallowedTools',
    'model',
    'permissionMode',
    'maxTurns',
    'skills',
    'mcpServers',
    'hooks',
    'memory',
    'background',
    'omitClaudeMd',
    'effort',
    'isolation',
    'color',
    'initialPrompt',
    'experimental',
    'autoCompactWindow',
})
PLUGIN_IGNORED_KEYS = ('permissionMode', 'hooks', 'mcpServers', 'initialPrompt')
MAX_NAME_LENGTH = 256
KEBAB_NAME = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
MODEL = re.compile(r'(?:sonnet|opus|haiku|fable)(?:\[1m\])?|inherit')
TRIGGER = re.compile(
    r'\b(use (this )?(skill |agent )?(when|after|proactively)|trigger when|'
    r'invoke when|call (this|it) when)\b',
    re.IGNORECASE,
)


class AgentFrontmatter(msgspec.Struct, rename='camel', frozen=True, kw_only=True):
    name: str | None = None
    description: str | None = None
    tools: str | list[str] | None = None
    disallowed_tools: str | list[str] | UnsetType = UNSET
    model: str | None = None
    permission_mode: str | None = None
    max_turns: int | UnsetType = UNSET


def check_name_value(name: str) -> list[Finding]:
    if name.startswith('-') or ':' in name or len(name) > MAX_NAME_LENGTH:
        return [
            error(
                f'name {name!r} makes Claude Code skip the file; a name cannot start with a '
                f"hyphen, contain ':' or be longer than {MAX_NAME_LENGTH} characters"
            )
        ]

    if KEBAB_NAME.fullmatch(name):
        return []

    return [warning(f'name {name!r} is not lowercase letters, digits and single hyphens')]


def check_name(frontmatter: AgentFrontmatter, *, plugin: bool) -> list[Finding]:
    name = frontmatter.name or ''
    if name.strip():
        return check_name_value(name)

    if plugin:
        return [warning('name is missing or empty; a plugin agent loads under its filename')]

    return [error('name is missing or empty; Claude Code skips the file as documentation')]


def check_description(frontmatter: AgentFrontmatter, *, plugin: bool) -> list[Finding]:
    description = frontmatter.description or ''
    if not description.strip():
        skipped = error('description is missing or empty; Claude Code skips the file')
        return [] if plugin else [skipped]

    if TRIGGER.search(description):
        return []

    return [
        warning(
            'description states a capability but no trigger condition; add '
            "'Use when ...' so Claude knows when to delegate to this agent"
        )
    ]


def check_quoting(agent: AgentText) -> list[Finding]:
    if not agent.unquoted_colon:
        return []

    return [
        warning(
            "description contains ':' and is not quoted in the source; quote it "
            'so a YAML reader cannot misparse it'
        )
    ]


def check_tool_names(entries: Sequence[str]) -> list[Finding]:
    return [
        warning(
            f'{entry!r} is not a tool name this check knows, nor an mcp__<server> or '
            'mcp__<server>__<tool> reference; check its spelling'
        )
        for entry in entries
        if not is_known_tool(entry)
    ]


def check_denylist(frontmatter: AgentFrontmatter) -> list[Finding]:
    if isinstance(frontmatter.disallowed_tools, UnsetType):
        return []

    return [
        warning(
            "'disallowedTools' is applied first and 'tools' is then resolved against the "
            'remaining pool, so a tool in both is removed; setting both rarely does what it '
            'looks like'
        )
    ]


def check_turn_budget(entries: Sequence[str], frontmatter: AgentFrontmatter) -> list[Finding]:
    if 'Bash' not in map(tool_name, entries) or not isinstance(frontmatter.max_turns, UnsetType):
        return []

    return [
        warning('agent can run commands but sets no maxTurns; a runaway delegation has no stop')
    ]


def check_tools(frontmatter: AgentFrontmatter) -> list[Finding]:
    if frontmatter.tools is None:
        return [
            warning(
                "no 'tools' list, so the agent inherits every tool the session has; "
                'list the tools it needs'
            )
        ]

    entries = tool_entries(frontmatter.tools)
    if not entries:
        return []

    return [
        *check_tool_names(entries),
        *check_denylist(frontmatter),
        *check_turn_budget(entries, frontmatter),
    ]


def check_model(frontmatter: AgentFrontmatter) -> list[Finding]:
    model = frontmatter.model
    if model is None or MODEL.fullmatch(model) or '-' in model:
        return []

    return [
        error(
            f'model {model!r} is not a Claude Code alias (sonnet, opus, haiku, fable), '
            "'inherit', or a full model ID"
        )
    ]


def check_unknown_keys(fields: Fields) -> list[Finding]:
    return [
        warning(f'{key!r} is not a documented frontmatter key; Claude Code ignores it')
        for key in sorted(set(fields) - KNOWN_KEYS)
    ]


def check_plugin_keys(fields: Fields) -> list[Finding]:
    return [
        warning(f'{key!r} is ignored in a plugin agents/ directory; Claude Code drops it')
        for key in PLUGIN_IGNORED_KEYS
        if key in fields
    ]


def check_permission_mode(frontmatter: AgentFrontmatter) -> list[Finding]:
    if frontmatter.permission_mode != 'bypassPermissions':
        return []

    return [
        warning(
            "a subagent that declares bypassPermissions keeps the main conversation's "
            'permission mode instead (v2.1.267 or later), so the setting does not skip prompts'
        )
    ]


def check_fields(fields: Fields, *, plugin: bool, builtin_errored: bool) -> list[Finding]:
    unknown = check_unknown_keys(fields)
    try:
        frontmatter = msgspec.convert(fields, AgentFrontmatter)
    except msgspec.ValidationError as problem:
        return [*unknown, *decode_problem(problem, builtin_errored=builtin_errored)]

    mode_findings = check_plugin_keys(fields) if plugin else check_permission_mode(frontmatter)
    return [
        *check_name(frontmatter, plugin=plugin),
        *check_description(frontmatter, plugin=plugin),
        *check_tools(frontmatter),
        *check_model(frontmatter),
        *unknown,
        *mode_findings,
    ]
