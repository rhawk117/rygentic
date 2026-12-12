"""Validates Claude Code hook configuration and tests hook scripts."""

import argparse
from typing import TYPE_CHECKING

from rygentic_core.cli import Arguments
from rygentic_core.validator import ClaudeValidator

from rygentic_hooktool.contract.command import configure_test
from rygentic_hooktool.validate.command import configure_validate

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_core.validator import PluginValidator


def create_parser(validator: PluginValidator) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='rygentic-hooktool', description=__doc__)
    commands = parser.add_subparsers(metavar='COMMAND', required=True)
    validate_help = 'check a hooks file, run claude plugin validate, then the checks both miss'
    test_help = 'run a hook script on a payload and check its output against the hook contract'
    validate = commands.add_parser('validate', help=validate_help, description=validate_help)
    test = commands.add_parser('test', help=test_help, description=test_help)
    configure_validate(validate, validator)
    configure_test(test)
    return parser


def main(argv: Sequence[str] | None = None, validator: PluginValidator | None = None) -> int:
    parser = create_parser(validator or ClaudeValidator())
    arguments = parser.parse_args(argv, namespace=Arguments())
    return arguments.handler.handle(arguments)


if __name__ == '__main__':
    raise SystemExit(main())
