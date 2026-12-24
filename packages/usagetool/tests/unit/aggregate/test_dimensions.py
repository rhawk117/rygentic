from copy import replace
from datetime import timedelta
from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.aggregate.dimensions import add_dimensions
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import (
    REPOSITORY,
    STARTED_AT,
    build_batch,
    build_call,
    build_response,
    build_source,
)

if TYPE_CHECKING:
    from rygentic_usagetool.aggregate.metrics import FactTable
    from rygentic_usagetool.store import UsageTables


def band_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        ('tokens', 'band'),
        [
            pytest.param(49_999, 'under 50k', id='below-50k'),
            pytest.param(50_000, '50k to 100k', id='at-50k'),
            pytest.param(99_999, '50k to 100k', id='below-100k'),
            pytest.param(100_000, '100k to 150k', id='at-100k'),
            pytest.param(150_000, '100k to 150k', id='at-150k'),
            pytest.param(150_001, 'over 150k', id='above-150k'),
        ],
    )


@pytest.fixture
def filled_tables() -> UsageTables:
    return create_tables((build_batch(),))


@pytest.fixture
def agent_call_tables() -> UsageTables:
    batch = build_batch()
    call = msgspec.structs.replace(build_call(), agent_id='s1-agent')
    return create_tables((replace(batch, calls=(call,)),))


class TestDimensions:
    def test_a_call_takes_its_columns_from_the_session_and_turn(
        self, filled_tables: UsageTables
    ) -> None:
        row = add_dimensions(filled_tables, 'calls').row(0, named=True)

        names = ('repository', 'branch', 'session', 'trigger', 'command', 'agent_type')
        assert [row[name] for name in names] == [REPOSITORY, 'main', 's1', 'human', None, 'main']
        assert (row['weekday'], row['hour']) == (STARTED_AT.isoweekday(), STARTED_AT.hour)

    def test_the_call_of_a_subagent_takes_its_type(self, agent_call_tables: UsageTables) -> None:
        assert add_dimensions(agent_call_tables, 'calls')['agent_type'].to_list() == ['Explore']

    def test_a_hook_is_named_by_its_name(self, filled_tables: UsageTables) -> None:
        assert add_dimensions(filled_tables, 'hooks')['hook'].to_list() == ['guard']

    @pytest.mark.parametrize(
        'table', ['sessions', 'turns', 'responses', 'calls', 'agents', 'hooks', 'events', 'commits']
    )
    def test_no_fact_is_lost_or_repeated(
        self, filled_tables: UsageTables, table: FactTable
    ) -> None:
        assert add_dimensions(filled_tables, table).height == getattr(filled_tables, table).height


class TestContextBand:
    @band_cases()
    def test_a_response_is_banded_by_all_its_input_tokens(self, tokens: int, band: str) -> None:
        response = msgspec.structs.replace(
            build_response(), input_tokens=tokens - 2, cache_read_tokens=1, cache_write_tokens=1
        )
        batch = FactBatch(source=build_source(), responses=(response,))

        responses = add_dimensions(create_tables((batch,)), 'responses')

        assert responses['context_band'].to_list() == [band]

    @given(
        before=st.integers(min_value=1, max_value=1000),
        after=st.integers(min_value=1, max_value=1000),
    )
    def test_a_call_takes_the_latest_response_before_it_of_its_agent(
        self, before: int, after: int
    ) -> None:
        earlier = msgspec.structs.replace(
            build_response(response_id='earlier'),
            at=STARTED_AT - timedelta(seconds=before),
            input_tokens=60_000,
        )
        later = msgspec.structs.replace(
            build_response(response_id='later'),
            at=STARTED_AT + timedelta(seconds=after),
            input_tokens=200_000,
        )
        other_agent = msgspec.structs.replace(
            build_response(response_id='agent'), agent_id='a1', input_tokens=120_000
        )
        batch = FactBatch(
            source=build_source(),
            responses=(later, earlier, other_agent),
            calls=(build_call(),),
        )

        calls = add_dimensions(create_tables((batch,)), 'calls')

        assert calls['context_band'].to_list() == ['50k to 100k']
