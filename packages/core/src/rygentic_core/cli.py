"""What the command lines of the rygentic tools share."""

import argparse
import sys
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from rygentic_core.errors import CannotCheckError

if TYPE_CHECKING:
    from rygentic_core.findings import Verdict

COULD_NOT_CHECK = 2


@runtime_checkable
class CommandHandler(Protocol):
    def handle(self, arguments: argparse.Namespace) -> int: ...


class Arguments(argparse.Namespace):
    handler: CommandHandler


@runtime_checkable
class TargetCheck(Protocol):
    def run(self) -> Verdict: ...


def report_check(check: TargetCheck) -> int:
    try:
        verdict = check.run()
    except CannotCheckError as problem:
        print(f'error: {problem}', file=sys.stderr)
        return COULD_NOT_CHECK

    print(verdict.render())
    return verdict.exit_code
