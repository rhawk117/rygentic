import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from operator import attrgetter
from pathlib import Path

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.errors import IncompatibleStateError, StateMissingError
from rygentic_skilltool.tune.store import FilePacketPublisher, JsonLoopStore, StateCodec

from packages.skilltool.tests.stored_values import SAMPLE_STATES, SamplePacket, SampleState


class AbandonedEditError(Exception):
    pass


class CounterState(msgspec.Struct, frozen=True, kw_only=True):
    value: int


def sample_store(directory: Path) -> JsonLoopStore[SampleState]:
    codec = StateCodec(state_type=SampleState)
    return JsonLoopStore(path=directory.joinpath('state.json'), codec=codec)


@pytest.fixture
def counter_store(tmp_path: Path) -> JsonLoopStore[CounterState]:
    codec = StateCodec(state_type=CounterState)
    store = JsonLoopStore(path=tmp_path.joinpath('counter.json'), codec=codec)
    with store.transaction() as session:
        session.commit(CounterState(value=0))

    return store


class TestJsonLoopStore:
    threads = 16

    def commit(self, store: JsonLoopStore[SampleState], state: SampleState) -> None:
        with store.transaction() as session:
            session.commit(state)

    def abandon_edit(self, store: JsonLoopStore[SampleState]) -> None:
        with store.transaction() as session:
            session.read()
            raise AbandonedEditError

    def increment(self, store: JsonLoopStore[CounterState], start: threading.Barrier) -> None:
        start.wait()
        with store.transaction() as session:
            session.commit(CounterState(value=session.read().value + 1))

    @given(states=st.lists(SAMPLE_STATES, min_size=1, max_size=3))
    def test_every_commit_is_visible_to_the_next_read(
        self, tmp_path_factory: pytest.TempPathFactory, states: list[SampleState]
    ) -> None:
        store = sample_store(tmp_path_factory.mktemp('commits'))

        for state in states:
            self.commit(store, state)
            assert store.read() == state

    @given(before=SAMPLE_STATES, after=SAMPLE_STATES)
    def test_an_abandoned_transaction_changes_nothing_and_frees_the_lock(
        self, tmp_path_factory: pytest.TempPathFactory, before: SampleState, after: SampleState
    ) -> None:
        store = sample_store(tmp_path_factory.mktemp('abandoned'))
        self.commit(store, before)

        with pytest.raises(AbandonedEditError):
            self.abandon_edit(store)

        assert store.read() == before
        self.commit(store, after)
        assert store.read() == after

    def test_concurrent_edits_are_never_lost(
        self, counter_store: JsonLoopStore[CounterState]
    ) -> None:
        start = threading.Barrier(self.threads)

        with ThreadPoolExecutor(max_workers=self.threads) as pool:
            edits = [pool.submit(self.increment, counter_store, start) for _ in range(self.threads)]

        assert [edit.exception() for edit in edits] == [None] * self.threads
        assert counter_store.read() == CounterState(value=self.threads)

    def test_a_truncated_file_is_an_incompatible_state(
        self, counter_store: JsonLoopStore[CounterState]
    ) -> None:
        counter_store.path.write_bytes(b'{"value": ')

        with pytest.raises(IncompatibleStateError):
            counter_store.read()

    def test_a_missing_file_is_a_missing_run(self, tmp_path: Path) -> None:
        with pytest.raises(StateMissingError):
            sample_store(tmp_path).read()


class TestFilePacketPublisher:
    private_mode = 0o600
    packets = st.lists(
        st.builds(
            SamplePacket,
            packet_id=st.from_regex(r'[a-z0-9][a-z0-9-]{0,15}', fullmatch=True),
            state=SAMPLE_STATES,
        ),
        max_size=4,
        unique_by=attrgetter('packet_id'),
    )

    @given(packets=packets)
    def test_every_packet_gets_a_private_file_that_holds_it(
        self, tmp_path_factory: pytest.TempPathFactory, packets: list[SamplePacket]
    ) -> None:
        directory = tmp_path_factory.mktemp('packets').joinpath('out')

        published = FilePacketPublisher[SamplePacket](directory=directory).publish(packets)

        paths = [Path(entry.path) for entry in published]
        stored = [msgspec.json.decode(path.read_bytes(), type=SamplePacket) for path in paths]
        assert [entry.packet_id for entry in published] == [packet.packet_id for packet in packets]
        assert stored == packets
        assert {stat.S_IMODE(path.stat().st_mode) for path in paths} <= {self.private_mode}
