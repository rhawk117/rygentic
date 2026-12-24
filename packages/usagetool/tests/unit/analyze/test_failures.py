from datetime import timedelta
from itertools import count
from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.analyze.failures import FailureLoops
from rygentic_usagetool.analyze.model import EntryReference
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import STARTED_AT
from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_usagetool.analyze.model import Insight
    from rygentic_usagetool.scope import CallStatus


def find_loops(
    statuses: Sequence[CallStatus], minutes: Sequence[int] | None = None
) -> list[Insight]:
    calls = tuple(
        create_call('s1', index, status=status, at=STARTED_AT + timedelta(minutes=minute))
        for index, (status, minute) in enumerate(zip(statuses, minutes or count(), strict=False))
    )
    tables = create_tables((create_session_batch('s1', calls=calls),))
    return FailureLoops().analyze(create_input(tables))


class TestFailureLoops:
    def test_errors_in_a_row_are_one_loop(self) -> None:
        [insight] = find_loops(['error', 'denied', 'error', 'error'])

        assert insight.subject == 'Bash git'
        assert insight.measures == {'loops': 1.0, 'calls': 3.0, 'minutes': 3.0 + 5 / 60_000}
        assert insight.examples == [EntryReference(session_id='s1', entry_uuid='s1-0')]

    def test_a_wait_counts_only_up_to_the_idle_limit(self) -> None:
        [insight] = find_loops(['error', 'error', 'error'], minutes=[0, 1, 121])

        assert insight.measures['minutes'] == pytest.approx(1 + 5 + 5 / 60_000)

    def test_a_success_in_between_breaks_the_loop(self) -> None:
        assert find_loops(['error', 'error', 'ok', 'error']) == []

    def test_empty_tables_give_no_insight(self) -> None:
        assert FailureLoops().analyze(create_empty_input()) == []
