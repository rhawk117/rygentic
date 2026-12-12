"""The `test` command."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
from rygentic_core.cli import report_check
from rygentic_core.files import read_text_file
from rygentic_core.findings import Verdict, error

from rygentic_hooktool.contract.expectations import (
    Expectations,
    check_contract,
    parse_field_expectation,
)
from rygentic_hooktool.contract.launch import hook_command, run_hook
from rygentic_hooktool.errors import PayloadNotJsonError
from rygentic_hooktool.json_object import decode_object

if TYPE_CHECKING:
    import argparse

    from rygentic_core.findings import Finding

MALFORMED_PAYLOAD = '{not json'
DEFAULT_TIMEOUT_SECONDS = 15.0


@dataclass(slots=True, kw_only=True, frozen=True)
class Payload:
    text: str
    event: str | None


def read_payload(path: Path) -> Payload:
    text = read_text_file(path)
    try:
        msgspec.json.decode(text)
    except msgspec.DecodeError as problem:
        raise PayloadNotJsonError(path=path, reason=str(problem)) from problem

    event = (decode_object(text) or {}).get('hook_event_name')
    return Payload(text=text, event=event if isinstance(event, str) else None)


@dataclass(slots=True, kw_only=True, frozen=True)
class ContractCheck:
    script: Path
    payload_path: Path
    expectations: Expectations
    timeout_seconds: float
    malformed: bool

    async def check_script(self) -> list[Finding]:
        payload = read_payload(self.payload_path)
        stdin_text = MALFORMED_PAYLOAD if self.malformed else payload.text
        run = await run_hook(hook_command(self.script), stdin_text, self.timeout_seconds)
        if run is None:
            return [
                error(
                    f'timed out after {self.timeout_seconds:g} s; '
                    'a real hook this slow stalls every matching call'
                )
            ]

        return check_contract(run, self.expectations, payload.event)

    def run(self) -> Verdict:
        return Verdict(
            label=f'{self.script.name} < {self.payload_path.name}',
            findings=tuple(asyncio.run(self.check_script())),
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class ContractHandler:
    def handle(self, arguments: argparse.Namespace) -> int:
        expectations = Expectations(
            exit_code=arguments.expect_exit,
            fields=tuple(arguments.expect_field),
            silent=arguments.expect_silent,
        )
        check = ContractCheck(
            script=arguments.script,
            payload_path=arguments.payload,
            expectations=expectations,
            timeout_seconds=arguments.timeout,
            malformed=arguments.malformed,
        )
        return report_check(check)


def configure_test(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('script', type=Path, metavar='SCRIPT', help='hook script to run')
    parser.add_argument('payload', type=Path, metavar='PAYLOAD', help='JSON file for stdin')
    parser.add_argument(
        '--expect-exit', type=int, default=0, metavar='CODE', help='exit code (default 0)'
    )
    parser.add_argument(
        '--expect-field',
        action='append',
        default=[],
        type=parse_field_expectation,
        metavar='KEY[=VALUE]',
        help='dotted key that must be in the JSON output, and optionally equal VALUE',
    )
    parser.add_argument('--expect-silent', action='store_true', help='expect empty stdout')
    parser.add_argument(
        '--malformed', action='store_true', help='send invalid JSON, not the payload'
    )
    parser.add_argument(
        '--timeout',
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        metavar='SECONDS',
        help=f'time limit (default {DEFAULT_TIMEOUT_SECONDS:g})',
    )
    parser.set_defaults(handler=ContractHandler())
