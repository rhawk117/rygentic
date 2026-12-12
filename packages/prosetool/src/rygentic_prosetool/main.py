"""Reports the mechanical signs of AI-generated prose as JSON."""

import argparse
import sys
from typing import TYPE_CHECKING, BinaryIO

from rygentic_core.cli import Arguments

from rygentic_prosetool.command import configure_scan

if TYPE_CHECKING:
    from collections.abc import Sequence


def create_parser(stdin: BinaryIO) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='rygentic-prosetool', description=__doc__)
    commands = parser.add_subparsers(metavar='COMMAND', required=True)
    scan_help = 'report the phrases and formatting that AI-generated prose overuses'
    scan = commands.add_parser('scan', help=scan_help, description=scan_help)
    configure_scan(scan, stdin)
    return parser


def main(argv: Sequence[str] | None = None, stdin: BinaryIO | None = None) -> int:
    parser = create_parser(sys.stdin.buffer if stdin is None else stdin)
    arguments = parser.parse_args(argv, namespace=Arguments())
    return arguments.handler.handle(arguments)


if __name__ == '__main__':
    raise SystemExit(main())
