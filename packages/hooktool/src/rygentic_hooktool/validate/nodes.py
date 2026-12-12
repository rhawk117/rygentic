"""Decodes the hooks object part by part, so one bad part does not hide the others."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
from rygentic_core.findings import error, warning

from rygentic_hooktool.events import EVENT_NAMES
from rygentic_hooktool.validate.schema import HookHandler, MatcherGroup

if TYPE_CHECKING:
    from msgspec import UnsetType
    from rygentic_core.findings import Finding

    from rygentic_hooktool.json_object import JsonObject


@dataclass(slots=True, kw_only=True, frozen=True)
class SchemaFinding:
    where: str
    finding: Finding


@dataclass(slots=True, kw_only=True, frozen=True)
class Handler:
    event: str
    where: str
    hook: HookHandler


@dataclass(slots=True, kw_only=True, frozen=True)
class Group:
    event: str
    where: str
    matcher: str | UnsetType
    handlers: tuple[Handler, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class Event:
    name: str
    is_empty: bool
    groups: tuple[Group, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class DecodedHooks:
    events: tuple[Event, ...] | None
    findings: tuple[SchemaFinding, ...]


def schema_finding(where: str, problem: msgspec.ValidationError) -> SchemaFinding:
    return SchemaFinding(where=where, finding=error(f'{where}: {problem}'))


def check_event_name(name: str, where: str) -> list[SchemaFinding]:
    if name in EVENT_NAMES:
        return []

    pascal_case = f'{name[:1].upper()}{name[1:]}'
    if pascal_case in EVENT_NAMES:
        message = f'{where}: event names are PascalCase; spell it {pascal_case}'
        return [SchemaFinding(where=where, finding=error(message))]

    message = f'{where}: {name!r} is not a hook event this check knows'
    return [SchemaFinding(where=where, finding=warning(message))]


def decode_group(
    event: str, where: str, raw_group: object
) -> tuple[Group | None, list[SchemaFinding]]:
    try:
        group = msgspec.convert(raw_group, MatcherGroup)
    except msgspec.ValidationError as problem:
        return None, [schema_finding(where, problem)]

    handlers: list[Handler] = []
    findings: list[SchemaFinding] = []
    for index, raw_handler in enumerate(group.hooks):
        handler_where = f'{where}.hooks.{index}'
        try:
            hook = msgspec.convert(raw_handler, HookHandler)
        except msgspec.ValidationError as problem:
            findings.append(schema_finding(handler_where, problem))
            continue

        handlers.append(Handler(event=event, where=handler_where, hook=hook))

    decoded = Group(event=event, where=where, matcher=group.matcher, handlers=tuple(handlers))
    return decoded, findings


def decode_event(name: str, entries: object) -> tuple[Event, list[SchemaFinding]]:
    where = f'hooks.{name}'
    findings = check_event_name(name, where)
    try:
        raw_groups = msgspec.convert(entries, list[object])
    except msgspec.ValidationError as problem:
        undecoded = Event(name=name, is_empty=False, groups=())
        return undecoded, [*findings, schema_finding(where, problem)]

    groups: list[Group] = []
    for index, raw_group in enumerate(raw_groups):
        group, group_findings = decode_group(name, f'{where}.{index}', raw_group)
        findings.extend(group_findings)
        if group is not None:
            groups.append(group)

    return Event(name=name, is_empty=not raw_groups, groups=tuple(groups)), findings


def decode_hooks(config: JsonObject | None) -> DecodedHooks:
    if config is None or 'hooks' not in config:
        return DecodedHooks(events=None, findings=())

    try:
        entries_by_event = msgspec.convert(config['hooks'], dict[str, object])
    except msgspec.ValidationError as problem:
        return DecodedHooks(events=None, findings=(schema_finding('hooks', problem),))

    events: list[Event] = []
    findings: list[SchemaFinding] = []
    for name, entries in entries_by_event.items():
        event, event_findings = decode_event(name, entries)
        events.append(event)
        findings.extend(event_findings)

    return DecodedHooks(events=tuple(events), findings=tuple(findings))
