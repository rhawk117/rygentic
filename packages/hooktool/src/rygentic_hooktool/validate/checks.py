"""Checks what the schema and Claude Code's validation both miss in a hooks file."""

from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from msgspec import UNSET
from rygentic_core.findings import error, warning

from rygentic_hooktool.errors import NotAnObjectError
from rygentic_hooktool.events import ENFORCEMENT_EVENTS, FOREGROUND_EVENTS, TimeoutDefaults
from rygentic_hooktool.validate.matchers import check_matcher
from rygentic_hooktool.validate.schema import CommandHook, HttpHook, McpToolHook
from rygentic_hooktool.validate.scripts import check_scripts

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_core.findings import Finding

    from rygentic_hooktool.json_object import JsonObject
    from rygentic_hooktool.validate.hooks_file import HooksFile
    from rygentic_hooktool.validate.nodes import DecodedHooks, Event, Handler

PLUGIN_TOP_LEVEL_KEYS = frozenset({'hooks', 'description'})
WEB_SCHEMES = frozenset({'http', 'https'})
SLOW_ENFORCEMENT_SECONDS = 10


def check_top_level(config: JsonObject) -> list[Finding]:
    return [
        error(
            f'unknown top-level field {key!r}; a plugin hooks file holds only hooks and description'
        )
        for key in sorted(config.keys() - PLUGIN_TOP_LEVEL_KEYS)
    ]


def check_command(where: str, hook: CommandHook) -> list[Finding]:
    return [] if hook.command.strip() else [error(f'{where}: command must not be empty')]


def check_http(where: str, hook: HttpHook) -> list[Finding]:
    findings = [
        error(f'{where}: allowedEnvVars[{index}] must be a non-empty string')
        for index, name in enumerate(hook.allowed_env_vars)
        if not name.strip()
    ]
    if hook.url.strip() and urlsplit(hook.url).scheme.lower() not in WEB_SCHEMES:
        findings.append(error(f'{where}: url must use http:// or https://'))

    return findings


def is_timeout_ignored(handler: Handler) -> bool:
    hook = handler.hook
    if not isinstance(hook, CommandHook) or handler.event in FOREGROUND_EVENTS:
        return False

    return hook.async_ and not hook.async_rewake


def check_timeout(handler: Handler) -> list[Finding]:
    hook = handler.hook
    if not isinstance(hook, CommandHook | HttpHook | McpToolHook) or is_timeout_ignored(handler):
        return []

    if hook.timeout is UNSET:
        default = TimeoutDefaults().seconds_for(handler.event)
        message = f'no timeout set; Claude Code applies its default of {default:g} s'
        return [warning(f'{handler.where}: {message}')]

    if handler.event not in ENFORCEMENT_EVENTS or hook.on_failure == 'block':
        return []

    if hook.runs_in_background or hook.timeout <= SLOW_ENFORCEMENT_SECONDS:
        return []

    return [
        warning(
            f'{handler.where}: timeout is {hook.timeout:g} s on {handler.event}; a timed-out hook '
            'does not block the call, so keep policy checks tight or set onFailure to "block"'
        )
    ]


def check_handler(handler: Handler, hooks_file: HooksFile) -> list[Finding]:
    hook = handler.hook
    findings = check_timeout(handler)
    if isinstance(hook, CommandHook):
        findings += check_scripts(handler.where, hook, hooks_file)
        findings += check_command(handler.where, hook)

    if isinstance(hook, HttpHook):
        findings += check_http(handler.where, hook)

    return findings


def check_event(event: Event, hooks_file: HooksFile) -> list[Finding]:
    if event.is_empty:
        return [error(f'hooks.{event.name}: must not be an empty array')]

    findings: list[Finding] = []
    for group in event.groups:
        findings += check_matcher(group)
        for handler in group.handlers:
            findings += check_handler(handler, hooks_file)

    return findings


def check_events(events: Sequence[Event], hooks_file: HooksFile) -> list[Finding]:
    if not events:
        return [error('hooks: must not be an empty object')]

    return [finding for event in events for finding in check_event(event, hooks_file)]


def check_hooks(
    hooks_file: HooksFile, decoded: DecodedHooks, *, builtin_errored: bool = False
) -> list[Finding]:
    config = hooks_file.config
    if config is None:
        if builtin_errored:
            return []

        raise NotAnObjectError(path=hooks_file.path)

    findings = check_top_level(config) if hooks_file.has_plugin_shape else []
    if decoded.events is not None:
        findings += check_events(decoded.events, hooks_file)

    return findings
