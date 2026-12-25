"""The saved facts as one polars frame per record class, and the port that keeps them."""

from copy import replace
from dataclasses import dataclass, fields
from itertools import chain
from operator import attrgetter
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import msgspec
import polars as pl

from rygentic_usagetool.ingest.records import (
    AgentRecord,
    CallRecord,
    CommitRecord,
    EventRecord,
    HookRecord,
    LabelRecord,
    ResponseRecord,
    SessionRecord,
    SourceRecord,
    TurnRecord,
)
from rygentic_usagetool.scope import RepositoryScope, SessionScope

if TYPE_CHECKING:
    from collections.abc import Iterable

    from rygentic_usagetool.ingest.records import FactBatch
    from rygentic_usagetool.scope import Scope


def select_column_type(annotation: object) -> pl.DataType:
    info = msgspec.inspect.type_info(annotation)
    if isinstance(info, msgspec.inspect.UnionType):
        info = next(
            member for member in info.types if not isinstance(member, msgspec.inspect.NoneType)
        )

    if isinstance(info, msgspec.inspect.IntType):
        return pl.Int64()

    if isinstance(info, msgspec.inspect.FloatType):
        return pl.Float64()

    if isinstance(info, msgspec.inspect.BoolType):
        return pl.Boolean()

    if isinstance(info, msgspec.inspect.DateTimeType):
        return pl.Datetime(time_unit='us', time_zone='UTC')

    return pl.String()


def create_table(
    record_type: type[msgspec.Struct], records: Iterable[msgspec.Struct]
) -> pl.DataFrame:
    schema = {
        column.name: select_column_type(column.type)
        for column in msgspec.structs.fields(record_type)
    }
    rows = list(map(msgspec.structs.astuple, records))
    return pl.DataFrame(rows, schema=schema, orient='row')


def create_fact_table(
    record_type: type[msgspec.Struct], name: str, batches: Iterable[FactBatch]
) -> pl.DataFrame:
    records = chain.from_iterable(map(attrgetter(name), batches))
    return create_table(record_type, records)


def order_by_source(batches: Iterable[FactBatch]) -> tuple[FactBatch, ...]:
    return tuple(sorted(batches, key=attrgetter('source.source_id')))


def keep_first_rows(table: pl.DataFrame, *keys: str) -> pl.DataFrame:
    return table.unique(subset=keys, keep='first', maintain_order=True)


def keep_first_responses(responses: pl.DataFrame, sessions: pl.DataFrame) -> pl.DataFrame:
    session_starts = sessions.select('session_id', 'started_at')
    started_responses = responses.join(
        session_starts, on='session_id', how='left', maintain_order='left'
    )
    ordered_responses = started_responses.sort(
        'started_at', 'session_id', nulls_last=True, maintain_order=True
    )
    return keep_first_rows(ordered_responses, 'response_id').drop('started_at')


def select_sessions(scope: Scope) -> pl.Expr:
    if isinstance(scope, SessionScope):
        return pl.col('session_id') == scope.session_id

    period = scope.period
    in_period = pl.col('started_at').is_between(period.start, period.end, closed='left')
    if isinstance(scope, RepositoryScope):
        return in_period & (pl.col('repository') == str(scope.root))

    if scope.include_temporary:
        return in_period

    return in_period & pl.col('is_temporary').not_()


@dataclass(slots=True, kw_only=True, frozen=True)
class UsageTables:
    sources: pl.DataFrame
    sessions: pl.DataFrame
    turns: pl.DataFrame
    responses: pl.DataFrame
    calls: pl.DataFrame
    agents: pl.DataFrame
    hooks: pl.DataFrame
    events: pl.DataFrame
    commits: pl.DataFrame
    labels: pl.DataFrame

    def within(self, scope: Scope) -> UsageTables:
        session_ids = self.sessions.filter(select_sessions(scope)).select('session_id')
        kept_tables = {
            table.name: getattr(self, table.name).join(
                session_ids, on='session_id', how='semi', maintain_order='left'
            )
            for table in fields(self)
        }
        return UsageTables(**kept_tables)


def keep_one_row_per_id(tables: UsageTables) -> UsageTables:
    first_start = pl.col('started_at').min().over('session_id')
    first_sessions = tables.sessions.filter(pl.col('started_at') == first_start)
    sessions = keep_first_rows(first_sessions, 'session_id')
    return replace(
        tables,
        sessions=sessions,
        turns=keep_first_rows(tables.turns, 'session_id', 'turn_id'),
        responses=keep_first_responses(tables.responses, sessions),
        calls=keep_first_rows(tables.calls, 'session_id', 'call_id'),
        agents=keep_first_rows(tables.agents, 'session_id', 'agent_id'),
    )


@runtime_checkable
class UsageStore(Protocol):
    def load(self) -> UsageTables: ...

    def prepare(self) -> None: ...

    def replace(
        self,
        batches: Iterable[FactBatch],
        *,
        found: Iterable[str] = (),
        deleted: Iterable[str] = (),
    ) -> None: ...


def create_every_row(batches: Iterable[FactBatch]) -> UsageTables:
    batches = order_by_source(batches)
    return UsageTables(
        sources=create_table(SourceRecord, map(attrgetter('source'), batches)),
        sessions=create_fact_table(SessionRecord, 'sessions', batches),
        turns=create_fact_table(TurnRecord, 'turns', batches),
        responses=create_fact_table(ResponseRecord, 'responses', batches),
        calls=create_fact_table(CallRecord, 'calls', batches),
        agents=create_fact_table(AgentRecord, 'agents', batches),
        hooks=create_fact_table(HookRecord, 'hooks', batches),
        events=create_fact_table(EventRecord, 'events', batches),
        commits=create_fact_table(CommitRecord, 'commits', batches),
        labels=create_fact_table(LabelRecord, 'labels', batches),
    )


def create_tables(batches: Iterable[FactBatch]) -> UsageTables:
    return keep_one_row_per_id(create_every_row(batches))
