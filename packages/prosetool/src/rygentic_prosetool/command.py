"""The `scan` command."""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

import msgspec
from rygentic_core.cli import COULD_NOT_CHECK
from rygentic_core.errors import CannotCheckError
from rygentic_core.files import read_text_file

from rygentic_prosetool.errors import UnreadableStdinError
from rygentic_prosetool.scan import Document, DocumentReport, ScanOptions, scan_document

if TYPE_CHECKING:
    from collections.abc import Sequence

STDIN = '-'
DEFAULT_THRESHOLD = ScanOptions().cluster_threshold


class ScanReport(msgspec.Struct, frozen=True, kw_only=True):
    documents: list[DocumentReport]

    @property
    def cluster_count(self) -> int:
        return sum(len(document.clusters) for document in self.documents)

    def render(self) -> str:
        return msgspec.json.format(msgspec.json.encode(self), indent=2).decode()


def read_stdin(stdin: BinaryIO) -> Document:
    try:
        return Document(source='<stdin>', text=stdin.read().decode('utf-8'))
    except (OSError, UnicodeError) as problem:
        raise UnreadableStdinError(reason=str(problem)) from problem


@dataclass(slots=True, kw_only=True, frozen=True)
class ScanHandler:
    stdin: BinaryIO

    def read_document(self, path: str) -> Document:
        if path == STDIN:
            return read_stdin(self.stdin)

        return Document(source=path, text=read_text_file(Path(path)))

    def scan(self, paths: Sequence[str], options: ScanOptions) -> ScanReport:
        documents = list(map(self.read_document, paths))
        return ScanReport(documents=[scan_document(document, options) for document in documents])

    def handle(self, arguments: argparse.Namespace) -> int:
        options = ScanOptions(cluster_threshold=arguments.cluster_threshold)
        try:
            report = self.scan(arguments.paths or [STDIN], options)
        except CannotCheckError as problem:
            print(f'error: {problem}', file=sys.stderr)
            return COULD_NOT_CHECK

        print(report.render())
        limit = arguments.fail_over
        return int(limit is not None and report.cluster_count > limit)


def parse_count(value: str) -> int:
    if not value.isdecimal():
        message = f'expected a whole number from 0, got {value!r}'
        raise argparse.ArgumentTypeError(message)

    return int(value)


def configure_scan(parser: argparse.ArgumentParser, stdin: BinaryIO) -> None:
    parser.add_argument(
        'paths', nargs='*', metavar='PATH', help='files to scan; none, or -, reads stdin'
    )
    parser.add_argument(
        '--cluster-threshold',
        type=parse_count,
        default=DEFAULT_THRESHOLD,
        metavar='N',
        help=f'rules that must match in one paragraph (default {DEFAULT_THRESHOLD})',
    )
    parser.add_argument(
        '--fail-over', type=parse_count, metavar='N', help='exit 1 above N clusters in total'
    )
    parser.set_defaults(handler=ScanHandler(stdin=stdin))
