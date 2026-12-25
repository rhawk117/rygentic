"""The `scan` and `compare` commands."""

import argparse
import sys
from dataclasses import dataclass
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec
from rygentic_core.cli import COULD_NOT_CHECK
from rygentic_core.errors import CannotCheckError

from rygentic_prosetool.compare import compare_documents
from rygentic_prosetool.documents import STDIN
from rygentic_prosetool.errors import RepeatedStdinError
from rygentic_prosetool.rules.catalog import DEFAULT_RULES
from rygentic_prosetool.scan import DocumentReport, ScanOptions, scan_document

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from rygentic_prosetool.compare import Comparison
    from rygentic_prosetool.documents import DocumentReader

DEFAULT_THRESHOLD = ScanOptions().cluster_threshold


class ScanReport(msgspec.Struct, frozen=True, kw_only=True):
    documents: list[DocumentReport]

    @property
    def cluster_count(self) -> int:
        return sum(len(document.clusters) for document in self.documents)

    def count_hits(self, rule_ids: Iterable[str]) -> int:
        found = [*(hit.rule_id for hit in document.hits) for document in self.documents]
        return sum(map(found.count, set(rule_ids)))


def render_report(report: msgspec.Struct) -> str:
    return msgspec.json.format(msgspec.json.encode(report), indent=2).decode()


@dataclass(slots=True, kw_only=True, frozen=True)
class ScanHandler:
    reader: DocumentReader

    def scan(self, paths: Sequence[str], options: ScanOptions) -> ScanReport:
        documents = list(map(self.reader.read_document, paths))
        return ScanReport(documents=[scan_document(document, options) for document in documents])

    def handle(self, arguments: argparse.Namespace) -> int:
        options = ScanOptions(cluster_threshold=arguments.cluster_threshold)
        try:
            report = self.scan(arguments.paths or [STDIN], options)
        except CannotCheckError as problem:
            print(f'error: {problem}', file=sys.stderr)
            return COULD_NOT_CHECK

        print(render_report(report))
        limit = arguments.fail_over
        is_clustered = limit is not None and report.cluster_count > limit
        return int(is_clustered or report.count_hits(arguments.forbid or ()) > 0)


@dataclass(slots=True, kw_only=True, frozen=True)
class CompareHandler:
    reader: DocumentReader

    def compare(self, before: str, after: str) -> Comparison:
        if before == after == STDIN:
            raise RepeatedStdinError

        documents = map(self.reader.read_document, (before, after))
        return compare_documents(*documents)

    def handle(self, arguments: argparse.Namespace) -> int:
        try:
            comparison = self.compare(arguments.before, arguments.after)
        except CannotCheckError as problem:
            print(f'error: {problem}', file=sys.stderr)
            return COULD_NOT_CHECK

        print(render_report(comparison))
        return int(not comparison.is_faithful)


def parse_count(value: str) -> int:
    if not value.isdecimal():
        message = f'expected a whole number from 0, got {value!r}'
        raise argparse.ArgumentTypeError(message)

    return int(value)


def configure_scan(parser: argparse.ArgumentParser, reader: DocumentReader) -> None:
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
    parser.add_argument(
        '--forbid',
        action='append',
        type=str.upper,
        choices=sorted(map(attrgetter('rule_id'), DEFAULT_RULES)),
        metavar='RULE',
        help='exit 1 when this rule matches anywhere, such as P14; repeat it for more rules',
    )
    parser.set_defaults(handler=ScanHandler(reader=reader))


def configure_compare(parser: argparse.ArgumentParser, reader: DocumentReader) -> None:
    parser.add_argument('before', metavar='BEFORE', help='the source text; - reads stdin')
    parser.add_argument('after', metavar='AFTER', help='the rewrite; - reads stdin')
    parser.set_defaults(handler=CompareHandler(reader=reader))
