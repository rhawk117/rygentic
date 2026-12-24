from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.analyze.context import ContextPressure
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import build_event, build_response
from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from rygentic_usagetool.store import UsageTables


@pytest.fixture
def pressured_tables() -> UsageTables:
    response = msgspec.structs.replace(build_response('s1'), input_tokens=60_000)
    calls = (
        create_call('s1', 0, status='error'),
        create_call('s1', 1),
        create_call('s1', 2, agent_id='unbanded'),
        create_call('s1', 3, agent_id='unbanded'),
    )
    events = (
        msgspec.structs.replace(build_event('s1'), detail='auto', entry_uuid='e1'),
        msgspec.structs.replace(build_event('s1'), detail='manual', tokens_before=300),
    )
    batch = create_session_batch('s1', calls=calls, responses=(response,), events=events)
    return create_tables((batch,))


@pytest.fixture
def even_tables() -> UsageTables:
    calls = (create_call('s1', 0, status='error'), create_call('s1', 1))
    batch = create_session_batch('s1', calls=calls, responses=(build_response('s1'),))
    return create_tables((batch,))


@pytest.fixture
def faultless_tables() -> UsageTables:
    batch = create_session_batch(
        's1', calls=(create_call('s1', 0),), responses=(build_response('s1'),)
    )
    return create_tables((batch,))


class TestContextPressure:
    def test_bands_and_compactions_are_measured(self, pressured_tables: UsageTables) -> None:
        compaction, band = ContextPressure().analyze(create_input(pressured_tables))

        assert compaction.measures == {
            'compactions': 2.0,
            'mean_tokens_before': 200.0,
            'automatic_share': 0.5,
        }
        assert [example.entry_uuid for example in compaction.examples] == ['e1']
        assert band.subject == '50k to 100k'
        assert band.measures == pytest.approx({
            'error_rate': 0.5,
            'overall_error_rate': 0.25,
            'calls': 2.0,
        })
        assert [example.entry_uuid for example in band.examples] == ['s1-0']

    def test_a_band_at_the_overall_rate_is_no_finding(self, even_tables: UsageTables) -> None:
        assert ContextPressure().analyze(create_input(even_tables)) == []

    def test_without_errors_there_is_no_band_finding(self, faultless_tables: UsageTables) -> None:
        assert ContextPressure().analyze(create_input(faultless_tables)) == []

    def test_empty_tables_give_no_insight(self) -> None:
        assert ContextPressure().analyze(create_empty_input()) == []
