from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_usagetool.analyze.churn import FileChurn
from rygentic_usagetool.analyze.model import AnalysisOptions
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_usagetool.scope import CallStatus
    from rygentic_usagetool.store import UsageTables


def create_edit_tables(statuses: Sequence[CallStatus]) -> UsageTables:
    edits = tuple(
        create_call('s1', index, tool='Edit', file_path='a.py', status=status)
        for index, status in enumerate(statuses)
    )
    return create_tables((create_session_batch('s1', calls=edits),))


@pytest.fixture
def edit_tables() -> UsageTables:
    churned = tuple(
        create_call('s1', index, tool='Edit', file_path='a.py', status=status)
        for index, status in enumerate(['ok', 'error', 'ok'])
    )
    spread = tuple(
        create_call('s2', index, tool='Write', file_path=file_path)
        for index, file_path in enumerate(['a.py', 'b.py'])
    )
    return create_tables((
        create_session_batch('s1', calls=churned),
        create_session_batch('s2', calls=spread),
    ))


class TestFileChurn:
    def test_only_a_file_edited_often_in_one_session_churns(self, edit_tables: UsageTables) -> None:
        [insight] = FileChurn().analyze(create_input(edit_tables))

        assert (insight.subject, insight.sessions) == ('a.py', 1)
        assert insight.measures == {'edits': 4.0, 'most_in_a_session': 3.0, 'errors': 1.0}
        assert [example.entry_uuid for example in insight.examples] == ['s1-0', 's1-1', 's1-2']

    @pytest.mark.regression
    @given(stops=st.lists(st.sampled_from(('denied', 'interrupted', 'unfinished'))))
    @example(stops=['denied'] * 3).via('denied edits counted as edits')
    def test_calls_that_never_ran_are_not_edits(self, stops: list[CallStatus]) -> None:
        tables = create_edit_tables(['ok', *stops, 'ok'])

        assert FileChurn().analyze(create_input(tables)) == []

    def test_the_limit_comes_from_the_options(self, edit_tables: UsageTables) -> None:
        options = AnalysisOptions(loop_length=1, insights_per_analysis=1)

        insights = FileChurn().analyze(create_input(edit_tables, options))

        assert [insight.subject for insight in insights] == ['a.py']

    def test_empty_tables_give_no_insight(self) -> None:
        assert FileChurn().analyze(create_empty_input()) == []
