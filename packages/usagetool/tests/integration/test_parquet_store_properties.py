from collections import Counter
from contextlib import contextmanager, nullcontext
from copy import replace
from dataclasses import dataclass
from datetime import timedelta
from itertools import chain
from operator import attrgetter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import msgspec
import pytest
from filelock import FileLock
from hypothesis import example, given, settings
from hypothesis import strategies as st
from rygentic_usagetool.errors import StoreBusyError, StoreUnavailableError, StoreVersionError
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.parquet_store import TABLE_NAMES, TABLE_VERSION, create_usage_store
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.fakes import MemoryUsageStore
from packages.usagetool.tests.records import (
    STARTED_AT,
    build_batch,
    build_call,
    build_commit,
    build_response,
    build_session,
    build_source,
    build_turn,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable
    from contextlib import AbstractContextManager

    from rygentic_usagetool.ingest.records import CallRecord, ResponseRecord, TurnRecord
    from rygentic_usagetool.store import UsageStore

EMPTY_TABLES = create_tables(())

SESSION_IDS = ('s1', 's2', 's3')
SOURCE_IDS = (*map('transcript:{}'.format, SESSION_IDS), 'subagent:s1', 'subagent:s2', 'git:app')

amounts = st.lists(st.none() | st.integers(0, 1000), max_size=2).map(enumerate).map(list)


@st.composite
def build_drawn_records(
    draw: st.DrawFn, source_id: str
) -> tuple[tuple[TurnRecord, ...], tuple[CallRecord, ...]]:
    turn, call = build_turn(source_id), build_call(source_id)
    turns = [msgspec.structs.replace(turn, turn_id=f'{i}', active_ms=v) for i, v in draw(amounts)]
    calls = [msgspec.structs.replace(call, call_id=f'{i}', duration_ms=v) for i, v in draw(amounts)]
    return tuple(turns), tuple(calls)


@st.composite
def build_drawn_batch(draw: st.DrawFn, source_id: str) -> FactBatch:
    kind, name = source_id.split(':')
    source = msgspec.structs.replace(
        build_source(name), source_id=source_id, rows=draw(st.integers(min_value=0, max_value=9))
    )
    if kind == 'git':
        session_ids = draw(st.lists(st.none() | st.sampled_from(SESSION_IDS), max_size=2))
        commits = tuple(map(build_commit, session_ids))
        return FactBatch(source=source, commits=commits)

    turns, calls = draw(build_drawn_records(source_id))
    if kind == 'subagent':
        response = build_response(name, f'{source_id}-response')
        responses = draw(st.sampled_from(((), (response,))))
        return FactBatch(source=source, turns=turns, calls=calls, responses=responses)

    session = msgspec.structs.replace(
        build_session(name),
        started_at=STARTED_AT + timedelta(minutes=draw(st.integers(min_value=0, max_value=2))),
        cost_usd=draw(st.none() | st.floats(min_value=0, max_value=100, allow_nan=False)),
    )
    responses = tuple(
        msgspec.structs.replace(
            build_response(name, response_id),
            output_tokens=draw(st.integers(min_value=0, max_value=9)),
        )
        for response_id in draw(st.lists(st.sampled_from(('r1', 'r2')), unique=True))
    )
    return replace(
        build_batch(name),
        source=source,
        sessions=(session,),
        turns=turns,
        calls=calls,
        responses=responses,
    )


batches_of_one_write = st.lists(
    st.sampled_from(SOURCE_IDS).flatmap(build_drawn_batch),
    max_size=3,
    unique_by=attrgetter('source.source_id'),
)
source_id_lists = st.lists(st.sampled_from((*SOURCE_IDS, 'transcript:unknown')), max_size=3)


def create_fork(session_id: str, offset: int) -> FactBatch:
    started_at = STARTED_AT + timedelta(minutes=offset)
    session = msgspec.structs.replace(build_session(session_id), started_at=started_at)
    response = build_response(session_id, 'r1')
    return replace(build_batch(session_id), sessions=(session,), responses=(response,))


def select_first_responses(batches: tuple[FactBatch, ...]) -> list[ResponseRecord]:
    starts = {
        session.session_id: session.started_at for batch in batches for session in batch.sessions
    }
    ranked = sorted(
        (
            (response.session_id not in starts, starts.get(response.session_id, STARTED_AT)),
            response.session_id,
            index,
            response,
        )
        for index, response in enumerate(chain.from_iterable(map(attrgetter('responses'), batches)))
    )
    first = {response.response_id: response for *_, response in reversed(ranked)}
    return list(first.values())


def collect_expected_rows(name: str, batches: tuple[FactBatch, ...]) -> Counter[tuple[object, ...]]:
    special = {
        'sources': map(attrgetter('source'), batches),
        'responses': select_first_responses(batches),
    }
    records = special.get(name, chain.from_iterable(map(attrgetter(name), batches)))
    return Counter(map(msgspec.structs.astuple, records))


def assert_store_holds(root: Path, batches: Iterable[FactBatch]) -> None:
    batches = tuple(batches)
    tables = create_usage_store(root).load()
    for name in TABLE_NAMES:
        table = getattr(tables, name)
        assert table.schema == getattr(EMPTY_TABLES, name).schema, name
        assert Counter(table.iter_rows()) == collect_expected_rows(name, batches), name


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplaceCall:
    batches: list[FactBatch]

    def write(self, store: UsageStore) -> None:
        store.replace(iter(self.batches))

    def update(self, held: dict[str, FactBatch]) -> dict[str, FactBatch]:
        return held | {batch.source.source_id: batch for batch in self.batches}

    def is_changing(self, _held: dict[str, FactBatch]) -> bool:
        return bool(self.batches)


@dataclass(frozen=True, slots=True, kw_only=True)
class FlagCall:
    found: list[str]
    deleted: list[str]

    def write(self, store: UsageStore) -> None:
        store.replace((), found=iter(self.found), deleted=iter(self.deleted))

    def update(self, held: dict[str, FactBatch]) -> dict[str, FactBatch]:
        model = MemoryUsageStore(batches=dict(held))
        model.replace((), found=self.found, deleted=self.deleted)
        return model.batches

    def is_changing(self, held: dict[str, FactBatch]) -> bool:
        return self.update(held) != held


any_call = st.builds(ReplaceCall, batches=batches_of_one_write) | st.builds(
    FlagCall, found=source_id_lists, deleted=source_id_lists
)
EMPTY_CALLS = (ReplaceCall(batches=[]), FlagCall(found=[], deleted=[]))
histories = st.lists(any_call, max_size=3)


def read_manifest(root: Path) -> bytes | None:
    manifest = root.joinpath('manifest.json')
    return manifest.read_bytes() if manifest.exists() else None


def find_generation(root: Path) -> int:
    return msgspec.json.decode(read_manifest(root) or b'{"generation": 0}')['generation']


def apply_calls(root: Path, calls: list[ReplaceCall | FlagCall]) -> dict[str, FactBatch]:
    store = create_usage_store(root)
    held: dict[str, FactBatch] = {}
    for call in calls:
        previous = {
            path: path.read_bytes() for path in root.glob(f'generation-{find_generation(root)}/*')
        }
        call.write(store)
        held = call.update(held)
        assert {path: path.read_bytes() for path in previous} == previous

    return held


@contextmanager
def hold_lock(root: Path) -> Generator[None]:
    root.mkdir(parents=True, exist_ok=True)
    with FileLock(root.joinpath('write.lock')):
        yield


@contextmanager
def block_path(path: Path) -> Generator[None]:
    path.mkdir(parents=True)
    try:
        yield
    finally:
        path.rmdir()


def block_manifest(root: Path) -> AbstractContextManager[None]:
    return block_path(root.joinpath('manifest.json.tmp'))


def block_table(root: Path) -> AbstractContextManager[None]:
    target = root.joinpath(f'generation-{find_generation(root) + 1}', 'calls.parquet')
    target.unlink(missing_ok=True)
    return block_path(target)


@contextmanager
def save_other_version(root: Path) -> Generator[None]:
    root.mkdir(parents=True, exist_ok=True)
    manifest = root.joinpath('manifest.json')
    saved = read_manifest(root)
    manifest.write_text(f'{{"version": {TABLE_VERSION + 1}, "generation": 1}}')
    try:
        yield
    finally:
        manifest.unlink()
        if saved is not None:
            manifest.write_bytes(saved)


failures = st.sampled_from((
    (hold_lock, StoreBusyError),
    (save_other_version, StoreVersionError),
    (block_manifest, StoreUnavailableError),
    (block_table, StoreUnavailableError),
))


class TestCallSequences:
    @settings(deadline=None)
    @given(calls=histories)
    @example(
        calls=[
            ReplaceCall(batches=[create_fork(*fork) for fork in (('s1', 1), ('s3', 0), ('s2', 0))]),
            FlagCall(found=[], deleted=['transcript:s1']),
        ]
    ).via('forks that start together after a later one, then a mark that keeps the old generation')
    def test_a_new_instance_loads_the_last_batch_of_each_source(
        self, calls: list[ReplaceCall | FlagCall]
    ) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory).joinpath('nested', 'store [1]')
            held = apply_calls(root, calls)
            assert_store_holds(root, held.values())

    @settings(deadline=None)
    @given(calls=histories, last=any_call, failure=failures)
    def test_a_failed_write_changes_nothing(
        self,
        calls: list[ReplaceCall | FlagCall],
        last: ReplaceCall | FlagCall,
        failure: tuple[Callable[[Path], AbstractContextManager[None]], type[Exception]],
    ) -> None:
        arrange, error = failure
        with TemporaryDirectory() as directory:
            root = Path(directory).joinpath('store')
            root.mkdir()
            root.joinpath('generation-stray').touch()
            held = apply_calls(root, calls)
            store = create_usage_store(root)
            is_refused = last.is_changing(held) or (
                last not in EMPTY_CALLS and error is not StoreUnavailableError
            )
            saved = read_manifest(root)
            raised = pytest.raises(error) if is_refused else nullcontext()
            with arrange(root), raised:
                last.write(store)

            assert read_manifest(root) == saved
            assert_store_holds(root, held.values())
            last.write(store)
            assert_store_holds(root, last.update(held).values())
