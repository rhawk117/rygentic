from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.analyze.correlations import Correlations
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import build_agent, build_event, build_response
from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import FactBatch
    from rygentic_usagetool.store import UsageTables


def create_growing_batch(session: int) -> FactBatch:
    session_id = f's{session}'
    calls = tuple(
        create_call(session_id, index, status='error' if index < session else 'ok')
        for index in range(2 * session + 1)
    )
    response = msgspec.structs.replace(build_response(session_id), output_tokens=100 * session)
    agents = tuple(
        msgspec.structs.replace(build_agent(session_id), agent_id=f'{session_id}-{index}')
        for index in range(session)
    )
    events = (build_event(session_id),) * session
    return create_session_batch(
        session_id, calls=calls, responses=(response,), agents=agents, events=events
    )


def create_growing_tables(sessions: int) -> UsageTables:
    return create_tables(map(create_growing_batch, range(sessions)))


@pytest.fixture
def growing_tables() -> UsageTables:
    return create_growing_tables(8)


@pytest.fixture
def few_tables() -> UsageTables:
    return create_growing_tables(4)


class TestCorrelations:
    def test_measures_that_rise_together_are_named_without_a_cause(
        self, growing_tables: UsageTables
    ) -> None:
        [insight, *_] = Correlations().analyze(create_input(growing_tables))

        assert (insight.subject, insight.sessions) == ('calls and error_rate', 8)
        assert insight.measures['correlation'] == pytest.approx(1.0)
        assert insight.measures['interval_low'] > 0

    def test_measures_that_only_follow_session_size_are_not_paired(
        self, growing_tables: UsageTables
    ) -> None:
        insights = Correlations().analyze(create_input(growing_tables))

        assert [insight.subject for insight in insights] == ['calls and error_rate']

    def test_too_few_sessions_give_no_insight(self, few_tables: UsageTables) -> None:
        assert Correlations().analyze(create_input(few_tables)) == []

    def test_empty_tables_give_no_insight(self) -> None:
        assert Correlations().analyze(create_empty_input()) == []
