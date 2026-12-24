from copy import replace
from dataclasses import fields
from datetime import timedelta
from typing import TYPE_CHECKING

import msgspec
import pytest
from filelock import FileLock
from polars.testing import assert_frame_equal
from rygentic_usagetool.errors import StoreBusyError, StoreUnavailableError, StoreVersionError
from rygentic_usagetool.parquet_store import create_usage_store
from rygentic_usagetool.store import UsageTables, create_tables

from packages.usagetool.tests.records import (
    STARTED_AT,
    build_batch,
    build_response,
    build_session,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from rygentic_usagetool.ingest.records import FactBatch
    from rygentic_usagetool.store import UsageStore

TABLE_NAMES = tuple(table.name for table in fields(UsageTables))


def assert_same_tables(loaded: UsageTables, expected: UsageTables) -> None:
    for name in TABLE_NAMES:
        assert_frame_equal(getattr(loaded, name), getattr(expected, name), check_row_order=False)


def create_fork(session_id: str, offset: int) -> FactBatch:
    started_at = STARTED_AT + timedelta(minutes=offset)
    session = msgspec.structs.replace(build_session(session_id), started_at=started_at)
    response = build_response(session_id, 'shared')
    return replace(build_batch(session_id), sessions=(session,), responses=(response,))


def read_files(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in root.rglob('*.*') if path.suffix != '.lock'}


@pytest.fixture
def store_root(tmp_path: Path) -> Path:
    return tmp_path.joinpath('store')


@pytest.fixture
def store(store_root: Path) -> UsageStore:
    return create_usage_store(store_root)


@pytest.fixture
def filled_store(store: UsageStore) -> UsageStore:
    store.replace((build_batch('s1'), build_batch('s2')))
    return store


def write_calls(store: UsageStore) -> None:
    store.replace((build_batch('s3'),))


def mark_first(store: UsageStore) -> None:
    store.mark_deleted(('transcript:s1',))


def writer_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'write', [pytest.param(write_calls, id='replace'), pytest.param(mark_first, id='mark')]
    )


class TestLoad:
    def test_a_missing_store_has_empty_tables_and_is_not_created(
        self, store: UsageStore, store_root: Path
    ) -> None:
        assert_same_tables(store.load(), create_tables(()))
        assert not store_root.exists()

    @pytest.mark.usefixtures('filled_store')
    def test_another_instance_reads_the_saved_rows(self, store_root: Path) -> None:
        loaded = create_usage_store(store_root).load()

        assert_same_tables(loaded, create_tables((build_batch('s1'), build_batch('s2'))))


class TestReplace:
    def test_it_swaps_the_rows_of_the_source_and_keeps_the_others(
        self, filled_store: UsageStore
    ) -> None:
        emptied = replace(build_batch('s1'), calls=())

        filled_store.replace((emptied,))

        assert_same_tables(filled_store.load(), create_tables((emptied, build_batch('s2'))))

    def test_a_shared_response_is_saved_for_every_session(self, store: UsageStore) -> None:
        store.replace((create_fork('first', 0), create_fork('second', 1)))
        loaded_first = store.load().responses['session_id'].to_list()

        store.replace((replace(create_fork('first', 0), responses=()),))
        loaded_after = store.load().responses['session_id'].to_list()

        assert (loaded_first, loaded_after) == (['first'], ['second'])

    @pytest.mark.usefixtures('filled_store')
    def test_only_the_current_and_previous_generations_are_kept(
        self, store: UsageStore, store_root: Path
    ) -> None:
        write_calls(store)
        write_calls(store)

        folders = sorted(path.name for path in store_root.glob('generation-*'))
        assert folders == ['generation-2', 'generation-3']


class TestMarkDeleted:
    def test_only_the_sessions_of_those_sources_lose_their_transcript(
        self, filled_store: UsageStore
    ) -> None:
        mark_first(filled_store)

        sessions = filled_store.load().sessions.sort('session_id')
        assert sessions['has_transcript'].to_list() == [False, True]
        assert filled_store.load().calls.height == 2

    def test_marking_the_same_sources_again_writes_nothing(
        self, filled_store: UsageStore, store_root: Path
    ) -> None:
        mark_first(filled_store)
        files_before = read_files(store_root)

        mark_first(filled_store)

        assert read_files(store_root) == files_before


class TestRefusedWrite:
    @writer_cases()
    def test_a_held_lock_raises_busy(
        self, filled_store: UsageStore, store_root: Path, write: Callable[[UsageStore], None]
    ) -> None:
        with FileLock(store_root.joinpath('write.lock')), pytest.raises(StoreBusyError):
            write(filled_store)

    @writer_cases()
    def test_a_failed_write_leaves_the_old_tables(
        self, filled_store: UsageStore, store_root: Path, write: Callable[[UsageStore], None]
    ) -> None:
        store_root.joinpath('manifest.json.tmp').mkdir()

        with pytest.raises(StoreUnavailableError):
            write(filled_store)

        assert_same_tables(
            filled_store.load(), create_tables((build_batch('s1'), build_batch('s2')))
        )

    @writer_cases()
    def test_an_unknown_version_changes_nothing(
        self, filled_store: UsageStore, store_root: Path, write: Callable[[UsageStore], None]
    ) -> None:
        store_root.joinpath('manifest.json').write_text('{"version": 2, "generation": 1}')
        files_before = read_files(store_root)

        with pytest.raises(StoreVersionError):
            write(filled_store)

        with pytest.raises(StoreVersionError):
            filled_store.load()

        assert read_files(store_root) == files_before


class TestUnavailableStore:
    @pytest.mark.parametrize(
        'damaged_file', ['manifest.json', 'generation-1/calls.parquet'], ids=['manifest', 'table']
    )
    def test_an_unreadable_file_raises_unavailable(
        self, filled_store: UsageStore, store_root: Path, damaged_file: str
    ) -> None:
        store_root.joinpath(damaged_file).write_bytes(b'not a store file')

        with pytest.raises(StoreUnavailableError):
            filled_store.load()

    def test_a_file_in_place_of_the_folder_raises_unavailable(
        self, store: UsageStore, store_root: Path
    ) -> None:
        store_root.write_text('')

        with pytest.raises(StoreUnavailableError):
            write_calls(store)
