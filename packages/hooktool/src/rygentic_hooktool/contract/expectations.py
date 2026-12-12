"""Compares one run of a hook with the hook contract and with what the caller expects."""

import argparse
from dataclasses import dataclass
from functools import reduce
from itertools import chain
from typing import TYPE_CHECKING

import msgspec
from msgspec import UNSET
from rygentic_core.findings import error, warning

from rygentic_hooktool.contract.output import read_stdout
from rygentic_hooktool.events import EVENT_NAMES, EXIT_2_IGNORED_EVENTS, PLAIN_TEXT_EVENTS

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

    from rygentic_hooktool.contract.launch import HookRun
    from rygentic_hooktool.contract.output import HookStdout
    from rygentic_hooktool.json_object import JsonObject

EXCERPT_CHARACTERS = 300
SUCCESS_EXIT_CODE = 0
BLOCKING_EXIT_CODE = 2


@dataclass(slots=True, kw_only=True, frozen=True)
class FieldExpectation:
    key: str
    expected: str | None = None


@dataclass(slots=True, kw_only=True, frozen=True)
class Expectations:
    exit_code: int = SUCCESS_EXIT_CODE
    fields: tuple[FieldExpectation, ...] = ()
    silent: bool = False


def parse_field_expectation(spec: str) -> FieldExpectation:
    key, separator, expected = spec.partition('=')
    if not key:
        message = f'{spec!r} has an empty key'
        raise argparse.ArgumentTypeError(message)

    return FieldExpectation(key=key, expected=expected if separator else None)


def check_exit(run: HookRun, expected: int) -> list[Finding]:
    if run.exit_code == expected:
        return []

    non_blocking = ' (any exit other than 0 or 2 is a non-blocking error; only exit 2 blocks)'
    hint = '' if run.exit_code in {SUCCESS_EXIT_CODE, BLOCKING_EXIT_CODE} else non_blocking
    stderr = run.stderr.strip()[:EXCERPT_CHARACTERS]
    return [error(f'exit {run.exit_code}, expected {expected}{hint}; stderr: {stderr}')]


def check_ignored_exit(run: HookRun, event: str | None) -> list[Finding]:
    if run.exit_code != BLOCKING_EXIT_CODE or event not in EXIT_2_IGNORED_EVENTS:
        return []

    return [error(f'exit 2 does not block on {event}; the exit code is ignored there')]


def check_event_name(event: str | None) -> list[Finding]:
    if event in EVENT_NAMES:
        return []

    return [
        warning(
            'the payload has no known hook_event_name, so the output rules of its event '
            'were not applied'
        )
    ]


def check_stdout(stdout: HookStdout) -> list[Finding]:
    if stdout.kind != 'broken':
        return []

    return [
        error(
            'stdout starts with { and ends with } but is not one JSON object; '
            'Claude Code reports a hook error'
        )
    ]


def check_unread_text(run: HookRun, stdout: HookStdout, event: str | None) -> list[Finding]:
    if stdout.kind != 'text' or run.exit_code == BLOCKING_EXIT_CODE:
        return []

    if event not in EVENT_NAMES - PLAIN_TEXT_EVENTS:
        return []

    return [error(f'plain-text stdout is not read on {event}; print one JSON object or nothing')]


def equals_expected(value: object, expected: str) -> bool:
    try:
        wanted = msgspec.json.decode(expected)
    except msgspec.DecodeError:
        wanted = expected

    encoder = msgspec.json.Encoder(order='deterministic')
    return encoder.encode(value) == encoder.encode(wanted)


def child_of(value: object, key: str) -> object:
    return value.get(key, UNSET) if isinstance(value, dict) else UNSET


def check_field(output: JsonObject, expectation: FieldExpectation) -> list[Finding]:
    value = reduce(child_of, expectation.key.split('.'), output)
    if value is UNSET:
        return [error(f'missing field {expectation.key}')]

    expected = expectation.expected
    if expected is None or equals_expected(value, expected):
        return []

    actual = msgspec.json.encode(value).decode()
    return [error(f'{expectation.key}={actual}, expected {expected}')]


def check_silence(stdout: HookStdout, expectations: Expectations) -> list[Finding]:
    if not expectations.silent or stdout.kind == 'empty':
        return []

    return [error('expected empty stdout, got output')]


def check_contract(run: HookRun, expectations: Expectations, event: str | None) -> list[Finding]:
    stdout = read_stdout(run.stdout)
    output = stdout.fields or {}
    return [
        *check_exit(run, expectations.exit_code),
        *check_ignored_exit(run, event),
        *check_event_name(event),
        *check_stdout(stdout),
        *check_unread_text(run, stdout, event),
        *check_silence(stdout, expectations),
        *chain.from_iterable(check_field(output, field) for field in expectations.fields),
    ]
