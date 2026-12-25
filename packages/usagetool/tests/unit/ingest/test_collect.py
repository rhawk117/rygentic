from copy import replace
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import msgspec
import pytest
from rygentic_core.errors import CannotCheckError
from rygentic_usagetool.errors import SessionNotFoundError, StoreUnavailableError
from rygentic_usagetool.ingest.collect import CollectUsage, SourceSummary, UnreadableSource
from rygentic_usagetool.scope import EverythingScope, Period, SessionScope

from packages.usagetool.tests.fakes import MemoryUsageSource, MemoryUsageStore
from packages.usagetool.tests.records import STARTED_AT, build_batch

PERIOD = Period(start=STARTED_AT, end=STARTED_AT + timedelta(days=7))
EVERYTHING = EverythingScope(period=PERIOD)


def summarize(**counts: int) -> list[SourceSummary]:
    empty = SourceSummary(
        kind='transcript',
        added=0,
        updated=0,
        unchanged=0,
        kept_after_deletion=0,
        unreadable=0,
    )
    return [msgspec.structs.replace(empty, **counts)]


@dataclass(slots=True, kw_only=True, frozen=True)
class CollectHarness:
    source: MemoryUsageSource
    store: MemoryUsageStore
    collect_usage: CollectUsage


def create_harness(store: MemoryUsageStore) -> CollectHarness:
    source = MemoryUsageSource().add(build_batch('s1'), build_batch('s2'))
    return CollectHarness(
        source=source,
        store=store,
        collect_usage=CollectUsage(sources=(source,), store=store),
    )


@pytest.fixture
def harness() -> CollectHarness:
    return create_harness(MemoryUsageStore())


@pytest.fixture
def unwritable_harness() -> CollectHarness:
    problem = StoreUnavailableError(path=Path('store'), reason='read-only')
    return create_harness(MemoryUsageStore(problem=problem))


@pytest.fixture
def collected(harness: CollectHarness) -> CollectHarness:
    harness.collect_usage.execute(EVERYTHING)
    harness.source.reads.clear()
    return harness


class TestUnwritableStore:
    @pytest.mark.regression
    def test_nothing_is_read_for_a_store_that_cannot_be_written(
        self, unwritable_harness: CollectHarness
    ) -> None:
        with pytest.raises(StoreUnavailableError):
            unwritable_harness.collect_usage.execute(EVERYTHING)

        assert unwritable_harness.source.reads == []


class TestExecute:
    def test_the_first_run_saves_every_source(self, harness: CollectHarness) -> None:
        result = harness.collect_usage.execute(EVERYTHING)

        assert result.sources == summarize(added=2)
        assert not result.is_partial
        assert harness.store.load().sessions.height == 2

    def test_a_second_run_reads_nothing(self, collected: CollectHarness) -> None:
        result = collected.collect_usage.execute(EVERYTHING)

        assert collected.source.reads == []
        assert result.sources == summarize(unchanged=2)

    def test_a_changed_source_is_read_again(self, collected: CollectHarness) -> None:
        batch = build_batch('s1')
        grown = msgspec.structs.replace(batch.source, fingerprint='2:2', skipped_rows=3)
        collected.source.add(replace(batch, source=grown, unknown_types={'new-row': 2}))

        result = collected.collect_usage.execute(EVERYTHING)

        assert collected.source.reads == ['transcript:s1']
        assert result.sources == summarize(updated=1, unchanged=1)
        assert (result.skipped_rows, result.unknown_types) == (3, {'new-row': 2})

    @pytest.mark.parametrize(
        'problem',
        [CannotCheckError('gone'), OSError('gone')],
        ids=['cannot-check', 'os-error'],
    )
    def test_an_unreadable_source_does_not_stop_the_others(
        self, harness: CollectHarness, problem: Exception
    ) -> None:
        harness.source.problems['transcript:s1'] = problem

        result = harness.collect_usage.execute(EVERYTHING)

        assert result.is_partial
        assert result.unreadable == [UnreadableSource(source_id='transcript:s1', problem='gone')]
        assert result.sources == summarize(added=1, unreadable=1)
        assert harness.store.load().sessions['session_id'].to_list() == ['s2']

    def test_temporary_transcripts_left_out_are_counted(self, harness: CollectHarness) -> None:
        harness.source.temporary_ids.add('transcript:s2')

        left_out = harness.collect_usage.execute(EVERYTHING)
        included = harness.collect_usage.execute(replace(EVERYTHING, include_temporary=True))

        assert (left_out.temporary_left_out, included.temporary_left_out) == (1, 0)

    def test_an_unknown_session_is_not_found(self, harness: CollectHarness) -> None:
        with pytest.raises(SessionNotFoundError):
            harness.collect_usage.execute(SessionScope(session_id='missing'))


class TestDeletedSources:
    def test_a_deleted_source_keeps_its_facts(self, collected: CollectHarness) -> None:
        collected.source.remove('transcript:s1')

        result = collected.collect_usage.execute(EVERYTHING)

        sessions = collected.store.load().sessions.sort('session_id')
        assert result.sources == summarize(unchanged=1, kept_after_deletion=1)
        assert sessions['has_transcript'].to_list() == [False, True]

    def test_a_saved_source_outside_the_scope_is_not_deleted(
        self, collected: CollectHarness
    ) -> None:
        result = collected.collect_usage.execute(SessionScope(session_id='s2'))

        assert result.sources == summarize(unchanged=1)
        assert collected.store.load().sessions['has_transcript'].to_list() == [True, True]

    @pytest.mark.regression
    def test_a_source_that_is_found_again_has_its_transcript_without_a_read(
        self, collected: CollectHarness
    ) -> None:
        batch = collected.source.batches['transcript:s1']
        collected.source.remove('transcript:s1')
        collected.collect_usage.execute(EVERYTHING)
        collected.source.add(batch)

        collected.collect_usage.execute(EVERYTHING)

        assert collected.source.reads == []
        assert collected.store.load().sessions['has_transcript'].to_list() == [True, True]

    def test_a_saved_source_that_still_exists_is_not_deleted(
        self, collected: CollectHarness
    ) -> None:
        collected.source.temporary_ids.add('transcript:s1')

        result = collected.collect_usage.execute(EVERYTHING)

        assert result.sources == summarize(unchanged=1)
        assert collected.store.load().sessions['has_transcript'].to_list() == [True, True]

    def test_a_saved_source_of_a_kind_nothing_reads_is_not_deleted(
        self, collected: CollectHarness
    ) -> None:
        other_source = MemoryUsageSource(kind='subagent')
        collect_usage = CollectUsage(sources=(other_source,), store=collected.store)

        collect_usage.execute(EVERYTHING)

        assert collected.store.load().sessions['has_transcript'].to_list() == [True, True]

    def test_a_session_that_is_only_saved_is_found(self, collected: CollectHarness) -> None:
        collected.source.remove('transcript:s1')

        result = collected.collect_usage.execute(SessionScope(session_id='s1'))

        assert result.sources == summarize(kept_after_deletion=1)
