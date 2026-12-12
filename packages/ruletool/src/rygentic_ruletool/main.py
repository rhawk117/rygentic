"""Validates Claude Code rule files and audits the instruction files of a project."""

import argparse
from typing import TYPE_CHECKING

from rygentic_core.cli import Arguments

from rygentic_ruletool.command import configure_validate

if TYPE_CHECKING:
    from collections.abc import Sequence


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='rygentic-ruletool', description=__doc__)
    commands = parser.add_subparsers(metavar='COMMAND', required=True)
    validate_help = 'check a rule file, or audit the instruction files of a project'
    validate = commands.add_parser('validate', help=validate_help, description=validate_help)
    configure_validate(validate)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = create_parser().parse_args(argv, namespace=Arguments())
    return arguments.handler.handle(arguments)


if __name__ == '__main__':
    raise SystemExit(main())
