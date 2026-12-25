from datetime import timedelta
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.analyze.delegation import Delegation
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import STARTED_AT, build_agent, build_response
from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from rygentic_usagetool.store import UsageTables


@pytest.fixture
def delegated_tables() -> UsageTables:
    agent = msgspec.structs.replace(
        build_agent('s1'), is_finished=False, ended_at=STARTED_AT + timedelta(minutes=2)
    )
    calls = (
        create_call('s1', 0, agent_id=agent.agent_id, status='error'),
        create_call('s1', 1),
    )
    response = msgspec.structs.replace(build_response('s1'), agent_id=agent.agent_id)
    batch = create_session_batch('s1', calls=calls, agents=(agent,), responses=(response,))
    return create_tables((batch,))


class TestDelegation:
    def test_runs_are_measured_per_agent_type(self, delegated_tables: UsageTables) -> None:
        [insight] = Delegation().analyze(create_input(delegated_tables))

        assert (insight.subject, insight.sessions) == ('Explore', 1)
        assert insight.measures == {
            'runs': 1.0,
            'unfinished_share': 1.0,
            'output_tokens': 2.0,
            'error_rate': 1.0,
            'median_minutes': 2.0,
        }
        assert [example.entry_uuid for example in insight.examples] == ['s1-0']

    def test_empty_tables_give_no_insight(self) -> None:
        assert Delegation().analyze(create_empty_input()) == []
