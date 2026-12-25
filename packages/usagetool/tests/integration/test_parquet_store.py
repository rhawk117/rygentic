from copy import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import msgspec
import polars as pl
import pytest
from filelock import FileLock
from hypothesis import given, settings
from hypothesis import strategies as st
from polars.testing import assert_frame_equal
from rygentic_usagetool.errors import StoreBusyError, StoreUnavailableError, StoreVersionError
from rygentic_usagetool.parquet_store import TABLE_NAMES, TABLE_VERSION, create_usage_store
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.fakes import build_tied_batch
from packages.usagetool.tests.integration.table_layouts import create_table_layouts
from packages.usagetool.tests.records import (
    STARTED_AT,
    build_batch,
    build_response,
    build_session,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from rygentic_usagetool.ingest.records import FactBatch
    from rygentic_usagetool.store import UsageStore, UsageTables


def assert_same_tables(loaded: UsageTables, expected: UsageTables) -> None:
    for name in TABLE_NAMES:
        assert_frame_equal(getattr(loaded, name), getattr(expected, name), check_row_order=False)


def create_fork(session_id: str, offset: int) -> FactBatch:
    started_at = STARTED_AT + timedelta(minutes=offset)
    session = msgspec.structs.replace(build_session(session_id), started_at=started_at)
    response = build_response(session_id, 'shared')
    return replace(build_batch(session_id), sessions=(session,), responses=(response,))


def build_copy(name: str) -> FactBatch:
    batch = build_batch('s1')
    source = msgspec.structs.replace(batch.source, source_id=f'transcript:{name}')
    session = msgspec.structs.replace(batch.sessions[0], branch=name)
    return replace(batch, source=source, sessions=(session,))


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


@pytest.fixture
def read_only_store(filled_store: UsageStore, store_root: Path) -> Generator[UsageStore]:
    store_root.chmod(0o500)
    yield filled_store
    store_root.chmod(0o700)


def write_calls(store: UsageStore) -> None:
    store.replace((build_batch('s3'),))


def mark_first(store: UsageStore) -> None:
    store.replace((), deleted=('transcript:s1',))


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


class TestRepeatedSession:
    def test_it_is_loaded_once_whatever_the_order_of_saving(
        self, store: UsageStore, store_root: Path
    ) -> None:
        batches = tuple(map(build_copy, ('first', 'second')))
        store.replace(batches)
        loaded = store.load()
        reordered = create_usage_store(store_root.with_name('reordered'))

        reordered.replace(tuple(reversed(batches)))

        assert (loaded.sources.height, loaded.sessions.height, loaded.calls.height) == (2, 1, 1)
        assert_same_tables(reordered.load(), loaded)


class TestRowOrder:
    row_ids = st.lists(st.text(min_size=1, max_size=3), min_size=2, max_size=6, unique=True)

    @settings(deadline=None)
    @given(row_ids=row_ids)
    def test_tied_rows_of_a_source_keep_their_order_after_loading(self, row_ids: list[str]) -> None:
        with TemporaryDirectory() as directory:
            store = create_usage_store(Path(directory))
            store.replace((build_tied_batch(row_ids),))
            store.replace((build_batch('s0'),))

            loaded = create_usage_store(Path(directory)).load()

        of_tied_session = pl.col('session_id') == 's1'
        assert loaded.turns.filter(of_tied_session)['turn_id'].to_list() == row_ids
        assert loaded.calls.filter(of_tied_session)['call_id'].to_list() == row_ids


class TestTranscriptFlags:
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

    def test_a_found_source_has_its_transcript_again(self, filled_store: UsageStore) -> None:
        mark_first(filled_store)

        filled_store.replace((), found=('transcript:s1',))

        sessions = filled_store.load().sessions
        assert sessions['has_transcript'].to_list() == [True, True]

    def test_a_batch_and_a_deleted_source_are_one_generation(
        self, filled_store: UsageStore, store_root: Path
    ) -> None:
        filled_store.replace((build_batch('s3'),), deleted=('transcript:s1',))

        folders = sorted(path.name for path in store_root.glob('generation-*'))
        assert folders == ['generation-1', 'generation-2']


class TestTableLayout:
    @pytest.mark.usefixtures('filled_store')
    def test_the_saved_columns_are_those_of_the_table_version(self, store_root: Path) -> None:
        folder = store_root.joinpath('generation-1')
        saved = {
            name: list(pl.read_parquet_schema(folder.joinpath(f'{name}.parquet')).items())
            for name in TABLE_NAMES
        }
        layout = create_table_layouts().get(TABLE_VERSION, {})

        written = {name: list(columns.items()) for name, columns in layout.items()}

        assert saved == written, (
            'The saved tables changed. Raise TABLE_VERSION in parquet_store.py and add the '
            'layout of the new version to tests/integration/table_layouts.py.'
        )


class TestPrepare:
    def test_it_keeps_the_saved_tables(self, filled_store: UsageStore) -> None:
        before = filled_store.load()

        filled_store.prepare()

        assert_same_tables(filled_store.load(), before)

    def test_a_read_only_folder_raises_unavailable(self, read_only_store: UsageStore) -> None:
        with pytest.raises(StoreUnavailableError):
            read_only_store.prepare()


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
        manifest = f'{{"version": {TABLE_VERSION + 1}, "generation": 1}}'
        store_root.joinpath('manifest.json').write_text(manifest)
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
