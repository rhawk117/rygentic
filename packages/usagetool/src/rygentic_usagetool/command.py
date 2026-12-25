"""The `scopes`, `collect`, `aggregate`, `report`, `query` and `excerpt` commands."""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, get_args, runtime_checkable

import msgspec

from rygentic_usagetool.aggregate.aggregate import AGGREGATE_LIMIT, AggregateRequest, Aggregator
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.aggregate.metrics import Bucket, Dimension, Direction, Unit
from rygentic_usagetool.analyze.model import EntryReference
from rygentic_usagetool.analyze.report import BuildReport, create_analyses
from rygentic_usagetool.arguments import (
    add_scope_options,
    add_store_option,
    build_filters,
    parse_condition,
    parse_count,
    parse_dimensions,
    parse_names,
)
from rygentic_usagetool.errors import NoSessionsError
from rygentic_usagetool.excerpt import EXCERPT_CONTEXT, read_excerpt
from rygentic_usagetool.ingest.collect import CollectUsage
from rygentic_usagetool.query import QUERY_LIMIT, run_query
from rygentic_usagetool.scope import Period, SessionScope
from rygentic_usagetool.scopes import summarize_repositories

if TYPE_CHECKING:
    import argparse
    from typing import NoReturn

    from rygentic_usagetool.arguments import ScopeReader
    from rygentic_usagetool.ingest.sources import TranscriptSource, UsageSource
    from rygentic_usagetool.scope import Scope
    from rygentic_usagetool.store import UsageStore

BUCKETS = get_args(Bucket.__value__)


@runtime_checkable
class UsageAdapters(Protocol):
    def create_transcript_source(self, config_dir: Path) -> TranscriptSource: ...

    def create_sources(self, config_dir: Path) -> tuple[UsageSource, ...]: ...

    def create_store(self, root: Path) -> UsageStore: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class CommandContext:
    adapters: UsageAdapters
    scope_reader: ScopeReader
    config_dir: Path


class MetricSummary(msgspec.Struct, frozen=True, kw_only=True):
    name: str
    unit: Unit
    better: Direction
    dimensions: list[Dimension]


def render_json(value: object) -> str:
    return msgspec.json.format(msgspec.json.encode(value), indent=2).decode()


def list_metrics() -> list[MetricSummary]:
    return [
        MetricSummary(
            name=metric.name,
            unit=metric.unit,
            better=metric.better,
            dimensions=sorted(metric.dimensions),
        )
        for metric in create_metric_catalog().metrics
    ]


def include_previous_period(scope: Scope) -> Scope:
    if isinstance(scope, SessionScope):
        return scope

    period = Period(start=scope.period.previous.start, end=scope.period.end)
    return replace(scope, period=period)


@dataclass(slots=True, kw_only=True, frozen=True)
class ScopeArgument:
    parser: argparse.ArgumentParser
    scope_reader: ScopeReader

    def reject(self, problem: str) -> NoReturn:
        self.parser.error(problem)

    def require_scope(self, arguments: argparse.Namespace) -> Scope:
        if (problem := self.scope_reader.get_scope_problem(arguments)) is not None:
            self.reject(problem)

        return self.scope_reader.read_scope(arguments)


@dataclass(slots=True, kw_only=True, frozen=True)
class ScopesHandler:
    adapters: UsageAdapters

    def handle(self, arguments: argparse.Namespace) -> int:
        source = self.adapters.create_transcript_source(arguments.config_dir)
        summaries = summarize_repositories(source)
        if not arguments.include_temporary:
            summaries = [summary for summary in summaries if not summary.is_temporary]

        print(render_json(summaries))
        return 0


@dataclass(slots=True, kw_only=True, frozen=True)
class CollectHandler:
    adapters: UsageAdapters
    scope_argument: ScopeArgument

    def handle(self, arguments: argparse.Namespace) -> int:
        scope = include_previous_period(self.scope_argument.require_scope(arguments))
        collect_usage = CollectUsage(
            sources=self.adapters.create_sources(arguments.config_dir),
            store=self.adapters.create_store(arguments.store),
        )
        result = collect_usage.execute(scope)
        print(render_json(result))
        return int(result.is_partial)


@dataclass(slots=True, kw_only=True, frozen=True)
class AggregateHandler:
    adapters: UsageAdapters
    scope_argument: ScopeArgument

    def require_options(self, arguments: argparse.Namespace) -> None:
        options = {'--store': arguments.store, '--metric': arguments.metric}
        if missing := [name for name, value in options.items() if value is None]:
            message = f'the following arguments are required: {", ".join(missing)}'
            self.scope_argument.reject(message)

    def aggregate_rows(self, arguments: argparse.Namespace) -> list[dict[str, Any]]:
        self.require_options(arguments)
        scope = self.scope_argument.require_scope(arguments)
        tables = self.adapters.create_store(arguments.store).load().within(scope)
        if tables.sessions.is_empty():
            raise NoSessionsError(scope=scope)

        request = AggregateRequest(
            metrics=arguments.metric,
            by=arguments.by,
            bucket=arguments.bucket,
            filters=build_filters(arguments.where),
            limit=arguments.limit,
        )
        aggregator = Aggregator(catalog=create_metric_catalog())
        return aggregator.aggregate(tables, request).to_dicts()

    def handle(self, arguments: argparse.Namespace) -> int:
        rows = list_metrics() if arguments.list else self.aggregate_rows(arguments)
        print(render_json(rows))
        return 0


@dataclass(slots=True, kw_only=True, frozen=True)
class ReportHandler:
    adapters: UsageAdapters
    scope_argument: ScopeArgument

    def handle(self, arguments: argparse.Namespace) -> int:
        scope = self.scope_argument.require_scope(arguments)
        build_report = BuildReport(
            aggregator=Aggregator(catalog=create_metric_catalog()), analyses=create_analyses()
        )
        tables = self.adapters.create_store(arguments.store).load()
        print(render_json(build_report.execute(tables, scope)))
        return 0


@dataclass(slots=True, kw_only=True, frozen=True)
class QueryHandler:
    adapters: UsageAdapters

    def handle(self, arguments: argparse.Namespace) -> int:
        tables = self.adapters.create_store(arguments.store).load()
        rows = run_query(tables, arguments.sql, limit=arguments.limit)
        print(render_json(rows.to_dicts()))
        return 0


class ExcerptHandler:
    __slots__ = ()

    def handle(self, arguments: argparse.Namespace) -> int:
        reference = EntryReference(session_id=arguments.session, entry_uuid=arguments.entry)
        excerpt = read_excerpt(arguments.config_dir, reference, context=arguments.context)
        print(render_json(excerpt))
        return 0


def add_config_option(parser: argparse.ArgumentParser, context: CommandContext) -> None:
    parser.add_argument(
        '--config-dir',
        type=Path,
        default=context.config_dir,
        metavar='DIR',
        help='the Claude Code configuration folder (default CLAUDE_CONFIG_DIR, then ~/.claude)',
    )


def configure_scopes(parser: argparse.ArgumentParser, context: CommandContext) -> None:
    add_config_option(parser, context)
    parser.add_argument(
        '--include-temporary',
        action='store_true',
        help='also repositories under the temporary folder',
    )
    parser.set_defaults(handler=ScopesHandler(adapters=context.adapters))


def configure_collect(parser: argparse.ArgumentParser, context: CommandContext) -> None:
    add_config_option(parser, context)
    add_store_option(parser)
    add_scope_options(parser)
    scope_argument = ScopeArgument(parser=parser, scope_reader=context.scope_reader)
    handler = CollectHandler(adapters=context.adapters, scope_argument=scope_argument)
    parser.set_defaults(handler=handler)


def configure_aggregate(parser: argparse.ArgumentParser, context: CommandContext) -> None:
    add_config_option(parser, context)
    add_store_option(parser, required=False)
    add_scope_options(parser, required=False)
    parser.add_argument('--list', action='store_true', help='list the metrics and stop')
    parser.add_argument('--metric', type=parse_names, metavar='A,B', help='the metrics to compute')
    parser.add_argument(
        '--by', type=parse_dimensions, default=(), metavar='D,E', help='the dimensions to split by'
    )
    parser.add_argument('--bucket', choices=BUCKETS, help='also split by time')
    parser.add_argument(
        '--where',
        type=parse_condition,
        action='append',
        default=[],
        metavar='D=V',
        help='keep these values; repeat it for more values or dimensions',
    )
    parser.add_argument(
        '--limit',
        type=parse_count,
        default=AGGREGATE_LIMIT,
        metavar='N',
        help=f'rows to print (default {AGGREGATE_LIMIT})',
    )
    scope_argument = ScopeArgument(parser=parser, scope_reader=context.scope_reader)
    handler = AggregateHandler(adapters=context.adapters, scope_argument=scope_argument)
    parser.set_defaults(handler=handler)


def configure_report(parser: argparse.ArgumentParser, context: CommandContext) -> None:
    add_config_option(parser, context)
    add_store_option(parser)
    add_scope_options(parser)
    scope_argument = ScopeArgument(parser=parser, scope_reader=context.scope_reader)
    handler = ReportHandler(adapters=context.adapters, scope_argument=scope_argument)
    parser.set_defaults(handler=handler)


def configure_query(parser: argparse.ArgumentParser, context: CommandContext) -> None:
    add_config_option(parser, context)
    add_store_option(parser)
    parser.add_argument('sql', metavar='SQL', help='one statement over the saved tables')
    parser.add_argument(
        '--limit',
        type=parse_count,
        default=QUERY_LIMIT,
        metavar='N',
        help=f'rows to print (default {QUERY_LIMIT})',
    )
    parser.set_defaults(handler=QueryHandler(adapters=context.adapters))


def configure_excerpt(parser: argparse.ArgumentParser, context: CommandContext) -> None:
    add_config_option(parser, context)
    parser.add_argument('--session', required=True, metavar='ID', help='the session')
    parser.add_argument('--entry', required=True, metavar='UUID', help='the entry to read')
    parser.add_argument(
        '--context',
        type=parse_count,
        default=EXCERPT_CONTEXT,
        metavar='N',
        help=f'messages to show before and after (default {EXCERPT_CONTEXT})',
    )
    parser.set_defaults(handler=ExcerptHandler())
