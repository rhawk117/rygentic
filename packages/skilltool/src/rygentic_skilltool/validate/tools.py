"""Checks the rules listed in a skill's allowed-tools field."""

import re
import string
from typing import TYPE_CHECKING

from rygentic_core.findings import error, warning

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

COMMA = frozenset(',')
WHITESPACE = frozenset(string.whitespace)
TOOL_RULE = re.compile(r'\*|[A-Za-z][A-Za-z0-9_.*-]*(?:\([^()\r\n]+\))?')


def split_outside_parens(text: str, separators: frozenset[str]) -> list[str]:
    pieces = ['']
    depth = 0
    for char in text:
        depth = max(depth + (char == '(') - (char == ')'), 0)
        if depth == 0 and char in separators:
            pieces.append('')
            continue

        pieces[-1] += char

    return pieces


def split_tool_string(text: str) -> list[str]:
    entries: list[str] = []
    for segment in split_outside_parens(text, COMMA):
        words = [word for word in split_outside_parens(segment, WHITESPACE) if word]
        entries.extend(words or [''])

    return entries


def check_tool_entries(entries: list[str]) -> list[Finding]:
    findings = [
        error(f'allowed-tools entry {entry!r} is not a Claude Code rule such as Bash(uv *)')
        for entry in entries
        if entry and not TOOL_RULE.fullmatch(entry)
    ]

    if '' in entries:
        findings.append(error('allowed-tools contains an empty entry'))

    if '*' in entries and len(entries) > 1:
        findings.append(
            warning("allowed-tools contains '*' plus other entries; the others are redundant")
        )

    return findings


def check_tool_string(value: str) -> list[Finding]:
    if not value.strip():
        return [error('allowed-tools must not be an empty string')]

    return check_tool_entries(split_tool_string(value))


def check_tool_list(value: list[str]) -> list[Finding]:
    if not value:
        return [error('allowed-tools must not be an empty list')]

    return check_tool_entries([entry.strip() for entry in value])
