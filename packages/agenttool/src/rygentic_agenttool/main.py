"""Validates a Claude Code subagent file."""

import argparse
from typing import TYPE_CHECKING

from rygentic_core.cli import Arguments
from rygentic_core.validator import ClaudeValidator

from rygentic_agenttool.command import configure_validate

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_core.validator import PluginValidator


def create_parser(validator: PluginValidator) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='rygentic-agenttool', description=__doc__)
    commands = parser.add_subparsers(metavar='COMMAND', required=True)
    validate_help = 'run claude plugin validate on an agent file, then the checks it misses'
    validate = commands.add_parser('validate', help=validate_help, description=validate_help)
    configure_validate(validate, validator)
    return parser


def main(argv: Sequence[str] | None = None, validator: PluginValidator | None = None) -> int:
    parser = create_parser(validator or ClaudeValidator())
    arguments = parser.parse_args(argv, namespace=Arguments())
    return arguments.handler.handle(arguments)


if __name__ == '__main__':
    raise SystemExit(main())
