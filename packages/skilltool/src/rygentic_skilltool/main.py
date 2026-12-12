"""Validates a Claude Code skill and tunes the description that makes it load."""

import argparse
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from rygentic_core.validator import ClaudeValidator

from rygentic_skilltool.tune.command import configure_tune
from rygentic_skilltool.validate.command import configure_validate

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_core.validator import PluginValidator


@runtime_checkable
class CommandHandler(Protocol):
    def handle(self, arguments: argparse.Namespace) -> int: ...


class Arguments(argparse.Namespace):
    handler: CommandHandler


def create_parser(validator: PluginValidator) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='rygentic-skilltool', description=__doc__)
    commands = parser.add_subparsers(metavar='COMMAND', required=True)
    validate_help = 'run claude plugin validate, then the checks it misses'
    tune_help = 'tune skill descriptions against a labeled trigger set'
    validate = commands.add_parser('validate', help=validate_help, description=validate_help)
    tune = commands.add_parser('tune', help=tune_help, description=tune_help)
    configure_validate(validate, validator)
    configure_tune(tune)
    return parser


def main(argv: Sequence[str] | None = None, validator: PluginValidator | None = None) -> int:
    parser = create_parser(validator or ClaudeValidator())
    arguments = parser.parse_args(argv, namespace=Arguments())
    return arguments.handler.handle(arguments)


if __name__ == '__main__':
    raise SystemExit(main())
