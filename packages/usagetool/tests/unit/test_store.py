from copy import replace
from dataclasses import dataclass, fields
from datetime import timedelta, timezone
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
import polars as pl
import pytest
from hypothesis import given
from hypothesis import strategies as st
from polars.testing import assert_frame_equal
from rygentic_usagetool.scope import EverythingScope, Period, RepositoryScope, SessionScope
from rygentic_usagetool.store import UsageTables, create_tables

from packages.usagetool.tests.fakes import build_tied_batch
from packages.usagetool.tests.records import (
    REPOSITORY,
    STARTED_AT,
    build_batch,
    build_commit,
    build_response,
    build_session,
    build_source,
)

if TYPE_CHECKING:
    from datetime import datetime

    from _pytest.mark import ParameterSet
    from rygentic_usagetool.ingest.records import FactBatch
    from rygentic_usagetool.scope import Scope

TABLE_NAMES = tuple(table.name for table in fields(UsageTables))
UTC_DATETIME = pl.Datetime(time_unit='us', time_zone='UTC')
PERIOD = Period(start=STARTED_AT, end=STARTED_AT + timedelta(days=7))


def create_session_batch(session_id: str, **changes: object) -> FactBatch:
    batch = build_batch(session_id)
    return replace(batch, sessions=(replace(build_session(session_id), **changes),))


@dataclass(slots=True, kw_only=True, frozen=True)
class ScopeSelection:
    name: str
    scope: Scope
    session_ids: tuple[str, ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def scope_selection_cases() -> pytest.MarkDecorator:
    selections = (
        ScopeSelection(
            name='session', scope=SessionScope(session_id='late'), session_ids=('late',)
        ),
        ScopeSelection(
            name='everything',
            scope=EverythingScope(period=PERIOD),
            session_ids=('start', 'other'),
        ),
        ScopeSelection(
            name='with-temporary',
            scope=EverythingScope(period=PERIOD, include_temporary=True),
            session_ids=('start', 'other', 'temporary'),
        ),
        ScopeSelection(
            name='repository',
            scope=RepositoryScope(root=Path(REPOSITORY), period=PERIOD),
            session_ids=('start', 'temporary'),
        ),
    )
    return pytest.mark.parametrize('selection', [selection.param for selection in selections])


@pytest.fixture
def mixed_tables() -> UsageTables:
    return create_tables((
        create_session_batch('start', started_at=PERIOD.start),
        create_session_batch('other', repository='/work/other'),
        create_session_batch('temporary', is_temporary=True),
        create_session_batch('late', started_at=PERIOD.end),
    ))


class TestCreateTables:
    @pytest.mark.parametrize('name', TABLE_NAMES)
    def test_an_empty_table_has_the_columns_of_a_filled_one(self, name: str) -> None:
        empty = getattr(create_tables(()), name)
        filled = getattr(create_tables((build_batch(),)), name)

        assert (empty.height, filled.height) == (0, 1)
        assert empty.schema == filled.schema

    def test_column_types_come_from_the_record_fields(self) -> None:
        sessions = create_tables(()).sessions

        assert sessions.schema['session_id'] == pl.String
        assert sessions.schema['started_at'] == UTC_DATETIME
        assert sessions.schema['cost_usd'] == pl.Float64
        assert sessions.schema['lines_added'] == pl.Int64
        assert sessions.schema['is_temporary'] == pl.Boolean

    def test_a_datetime_is_kept_as_the_same_instant_in_utc(self) -> None:
        local_start = STARTED_AT.astimezone(timezone(timedelta(hours=-5)))

        tables = create_tables((create_session_batch('s1', started_at=local_start),))

        assert tables.sessions.item(0, 'started_at') == STARTED_AT


class TestSharedResponses:
    offsets = st.lists(st.integers(min_value=0, max_value=1000), min_size=1, unique=True)

    def create_fork(self, offset: int) -> FactBatch:
        session_id = f's{offset}'
        started_at = STARTED_AT + timedelta(minutes=offset)
        batch = create_session_batch(session_id, started_at=started_at)
        return replace(batch, responses=(build_response(session_id, 'shared'),))

    @given(offsets=offsets)
    def test_it_is_kept_once_for_the_session_that_started_first(self, offsets: list[int]) -> None:
        tables = create_tables(map(self.create_fork, offsets))

        assert tables.responses['session_id'].to_list() == [f's{min(offsets)}']


def create_copy(name: int, offset: int, amount: int) -> FactBatch:
    batch = build_batch('s1')
    started_at = STARTED_AT + timedelta(minutes=offset)
    session = msgspec.structs.replace(
        build_session('s1'), started_at=started_at, branch=f'branch-{name}'
    )
    return replace(
        batch,
        source=msgspec.structs.replace(batch.source, source_id=f'transcript:{name}'),
        sessions=(session,),
        turns=(msgspec.structs.replace(batch.turns[0], active_ms=amount),),
        calls=(msgspec.structs.replace(batch.calls[0], duration_ms=amount),),
        responses=(msgspec.structs.replace(batch.responses[0], output_tokens=amount),),
        agents=(msgspec.structs.replace(batch.agents[0], depth=amount),),
    )


def rank_copy(batch: FactBatch) -> tuple[datetime, str]:
    return batch.sessions[0].started_at, batch.source.source_id


class TestRepeatedSession:
    copies = st.lists(
        st.builds(
            create_copy,
            name=st.integers(min_value=0, max_value=9),
            offset=st.integers(min_value=0, max_value=2),
            amount=st.integers(min_value=0, max_value=2),
        ),
        min_size=2,
        max_size=4,
        unique_by=attrgetter('source.source_id'),
    )

    @pytest.mark.regression
    @given(batches=copies, data=st.data())
    def test_it_is_held_once_whatever_the_order_of_saving(
        self, batches: list[FactBatch], data: st.DataObject
    ) -> None:
        reordered = data.draw(st.permutations(batches))

        tables = create_tables(batches)

        [first_session] = min(batches, key=rank_copy).sessions
        assert tables.sessions['branch'].to_list() == [first_session.branch]
        assert (tables.turns.height, tables.calls.height, tables.agents.height) == (1, 1, 1)
        reordered_tables = create_tables(reordered)
        for name in TABLE_NAMES:
            assert_frame_equal(getattr(tables, name), getattr(reordered_tables, name))


class TestRowOrder:
    row_ids = st.lists(st.text(min_size=1, max_size=3), min_size=2, max_size=6, unique=True)

    @given(row_ids=row_ids)
    def test_tied_rows_of_a_source_keep_the_order_of_its_batch(self, row_ids: list[str]) -> None:
        tables = create_tables((build_tied_batch(row_ids), build_batch('s2')))

        of_first_session = pl.col('session_id') == 's1'
        assert tables.turns.filter(of_first_session)['turn_id'].to_list() == row_ids
        assert tables.calls.filter(of_first_session)['call_id'].to_list() == row_ids


class TestWithin:
    @scope_selection_cases()
    def test_every_table_keeps_the_rows_of_the_sessions_in_scope(
        self, mixed_tables: UsageTables, selection: ScopeSelection
    ) -> None:
        scoped = mixed_tables.within(selection.scope)

        kept = [getattr(scoped, name)['session_id'].to_list() for name in TABLE_NAMES]
        assert list(map(sorted, kept)) == [sorted(selection.session_ids)] * len(TABLE_NAMES)

    def test_rows_of_no_session_are_left_out(self) -> None:
        batch = replace(build_batch(), source=build_source(None), commits=(build_commit(None),))

        scoped = create_tables((batch,)).within(SessionScope(session_id='s1'))

        assert (scoped.sources.height, scoped.commits.height) == (0, 0)
