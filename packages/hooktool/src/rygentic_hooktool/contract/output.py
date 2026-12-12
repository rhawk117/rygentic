"""Reads a hook's stdout by the rules Claude Code documents."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import msgspec

from rygentic_hooktool.json_object import decode_object

if TYPE_CHECKING:
    from rygentic_hooktool.json_object import JsonObject

type StdoutKind = Literal['empty', 'json', 'text', 'broken']

OUTPUT_FIELDS = frozenset({
    'continue',
    'stopReason',
    'suppressOutput',
    'systemMessage',
    'terminalSequence',
    'decision',
    'reason',
    'hookSpecificOutput',
})


@dataclass(slots=True, kw_only=True, frozen=True)
class HookStdout:
    kind: StdoutKind
    fields: JsonObject | None = None


def is_json(line: str) -> bool:
    try:
        msgspec.json.decode(line)
    except msgspec.DecodeError:
        return False

    return True


def sets_output_field(line: str) -> bool:
    return not OUTPUT_FIELDS.isdisjoint(decode_object(line) or {})


def are_unrelated_json_lines(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    return all(map(is_json, lines)) and not any(map(sets_output_field, lines))


def read_stdout(raw: str) -> HookStdout:
    text = raw.strip()
    if not text:
        return HookStdout(kind='empty')

    if not (text.startswith('{') and text.endswith('}')):
        return HookStdout(kind='text')

    fields = decode_object(text)
    if fields is not None:
        return HookStdout(kind='json', fields=fields)

    return HookStdout(kind='text' if are_unrelated_json_lines(text) else 'broken')
