"""Reads what changed since the last run into the store and accounts for every source."""

from collections import Counter
from copy import replace
from dataclasses import dataclass
from itertools import chain
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec
import polars as pl
from rygentic_core.errors import CannotCheckError

from rygentic_usagetool.errors import SessionNotFoundError
from rygentic_usagetool.ingest.plan import PARSER_VERSION, plan_ingest
from rygentic_usagetool.ingest.records import FactBatch, SourceKind, SourceRecord
from rygentic_usagetool.scope import EverythingScope, SessionScope

if TYPE_CHECKING:
    from collections.abc import Iterable

    from rygentic_usagetool.ingest.plan import IngestPlan
    from rygentic_usagetool.ingest.sources import SourceItem, UsageSource
    from rygentic_usagetool.scope import Scope
    from rygentic_usagetool.store import UsageStore


class SourceSummary(msgspec.Struct, frozen=True, kw_only=True):
    kind: SourceKind
    added: int
    updated: int
    unchanged: int
    kept_after_deletion: int
    unreadable: int


class UnreadableSource(msgspec.Struct, frozen=True, kw_only=True):
    source_id: str
    problem: str


class CollectResult(msgspec.Struct, frozen=True, kw_only=True):
    sources: list[SourceSummary]
    unreadable: list[UnreadableSource]
    skipped_rows: int
    unknown_types: dict[str, int]
    temporary_left_out: int

    @property
    def is_partial(self) -> bool:
        return bool(self.unreadable)


def count_kinds(items: Iterable[SourceItem | SourceRecord], source_ids: set[str]) -> Counter[str]:
    return Counter(item.kind for item in items if item.source_id in source_ids)


@dataclass(slots=True, kw_only=True, frozen=True)
class CollectRun:
    plan: IngestPlan
    saved: tuple[SourceRecord, ...]
    deleted: tuple[str, ...]
    batches: tuple[FactBatch, ...]
    unreadable: tuple[UnreadableSource, ...]

    def summarize_sources(self, kinds: Iterable[SourceKind]) -> list[SourceSummary]:
        read_ids = {batch.source.source_id for batch in self.batches}
        unreadable_ids = set(map(attrgetter('source_id'), self.unreadable))
        added = count_kinds(self.plan.added, read_ids)
        updated = count_kinds(self.plan.changed, read_ids)
        unchanged = Counter(map(attrgetter('kind'), self.plan.unchanged))
        kept = count_kinds(self.saved, set(self.deleted))
        unreadable = count_kinds(chain(self.plan.added, self.plan.changed), unreadable_ids)
        return [
            SourceSummary(
                kind=kind,
                added=added[kind],
                updated=updated[kind],
                unchanged=unchanged[kind],
                kept_after_deletion=kept[kind],
                unreadable=unreadable[kind],
            )
            for kind in kinds
        ]

    def create_result(
        self, kinds: Iterable[SourceKind], *, temporary_left_out: int
    ) -> CollectResult:
        unknown_types = Counter[str]()
        for batch in self.batches:
            unknown_types.update(batch.unknown_types)

        return CollectResult(
            sources=self.summarize_sources(kinds),
            unreadable=list(self.unreadable),
            skipped_rows=sum(batch.source.skipped_rows for batch in self.batches),
            unknown_types=dict(unknown_types),
            temporary_left_out=temporary_left_out,
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class CollectUsage:
    sources: tuple[UsageSource, ...]
    store: UsageStore

    def find_saved_records(
        self, scope: Scope, found: tuple[SourceItem, ...]
    ) -> tuple[SourceRecord, ...]:
        tables = self.store.load()
        found_ids = [item.source_id for item in found]
        scoped_ids = tables.within(scope).sources['source_id'].to_list()
        is_compared = pl.col('source_id').is_in(list(chain(found_ids, scoped_ids)))
        rows = tables.sources.filter(is_compared).iter_rows(named=True)
        return tuple(msgspec.convert(row, SourceRecord) for row in rows)

    def read_item(self, item: SourceItem) -> FactBatch | UnreadableSource:
        source = next(source for source in self.sources if source.kind == item.kind)
        try:
            return source.read(item)
        except (CannotCheckError, OSError) as error:
            return UnreadableSource(source_id=item.source_id, problem=str(error))

    def is_deleted(self, record: SourceRecord) -> bool:
        readers = (source for source in self.sources if source.kind == record.kind)
        return any(source.is_deleted(record.source_id) for source in readers)

    def count_temporary_left_out(self, scope: Scope, found: tuple[SourceItem, ...]) -> int:
        if not isinstance(scope, EverythingScope) or scope.include_temporary:
            return 0

        widened = replace(scope, include_temporary=True)
        transcript_sources = (source for source in self.sources if source.kind == 'transcript')
        every_item = chain.from_iterable(source.discover(widened) for source in transcript_sources)
        found_ids = {item.source_id for item in found}
        return len({item.source_id for item in every_item} - found_ids)

    def execute(self, scope: Scope) -> CollectResult:
        found = tuple(chain.from_iterable(source.discover(scope) for source in self.sources))
        saved = self.find_saved_records(scope, found)
        if isinstance(scope, SessionScope) and not found and not saved:
            raise SessionNotFoundError(session_id=scope.session_id)

        plan = plan_ingest(found, saved, parser_version=PARSER_VERSION)
        unread = (*plan.added, *plan.changed)
        if unread:
            self.store.prepare()

        outcomes = tuple(map(self.read_item, unread))
        deleted_records = filter(self.is_deleted, plan.left_out)
        run = CollectRun(
            plan=plan,
            saved=saved,
            deleted=tuple(record.source_id for record in deleted_records),
            batches=tuple(item for item in outcomes if isinstance(item, FactBatch)),
            unreadable=tuple(item for item in outcomes if isinstance(item, UnreadableSource)),
        )
        self.store.replace(
            run.batches, found=(item.source_id for item in found), deleted=run.deleted
        )
        return run.create_result(
            map(attrgetter('kind'), self.sources),
            temporary_left_out=self.count_temporary_left_out(scope, found),
        )
