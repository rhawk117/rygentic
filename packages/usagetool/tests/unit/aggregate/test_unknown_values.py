from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.aggregate.aggregate import AggregateRequest, Aggregator
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import (
    build_call,
    build_hook,
    build_session,
    build_source,
    build_turn,
)

if TYPE_CHECKING:
    from rygentic_usagetool.store import UsageTables

AGGREGATOR = Aggregator(catalog=create_metric_catalog())
AMOUNTS = (
    'cost_usd',
    'lines_added',
    'turn_active_ms',
    'hook_duration_ms',
    'result_bytes',
    'call_duration_ms',
)


def create_known_batch(session_id: str) -> FactBatch:
    turn = build_turn(session_id)
    return FactBatch(
        source=build_source(session_id),
        sessions=(build_session(session_id),),
        turns=(turn, msgspec.structs.replace(turn, turn_id='unfinished', active_ms=None)),
        calls=(build_call(session_id),),
        hooks=(build_hook(session_id),),
    )


def create_unknown_batch(session_id: str) -> FactBatch:
    session = msgspec.structs.replace(build_session(session_id), cost_usd=None, lines_added=None)
    return FactBatch(
        source=build_source(session_id),
        sessions=(session,),
        turns=(msgspec.structs.replace(build_turn(session_id), active_ms=None),),
        calls=(msgspec.structs.replace(build_call(session_id), duration_ms=None),),
        hooks=(msgspec.structs.replace(build_hook(session_id), duration_ms=None),),
    )


@pytest.fixture
def partly_known_tables() -> UsageTables:
    absent = FactBatch(source=build_source('absent'), sessions=(build_session('absent'),))
    return create_tables((create_known_batch('known'), create_unknown_batch('unknown'), absent))


class TestUnknownValues:
    def test_a_group_is_null_only_when_its_rows_have_no_known_value(
        self, partly_known_tables: UsageTables
    ) -> None:
        request = AggregateRequest(metrics=AMOUNTS, by=('session',))

        rows = AGGREGATOR.aggregate(partly_known_tables, request)

        assert {row[0]: row[1:] for row in rows.rows()} == {
            'known': (0.5, 1, 100, 3, 20, 5.0),
            'unknown': (None, None, None, None, 20, None),
            'absent': (0.5, 1, 0, 0, 0, None),
        }

    def test_a_total_skips_the_unknown_values(self, partly_known_tables: UsageTables) -> None:
        rows = AGGREGATOR.aggregate(partly_known_tables, AggregateRequest(metrics=AMOUNTS))

        assert rows.rows() == [(1.0, 2, 100, 3, 40, 5.0)]

    def test_no_rows_at_all_give_zero(self) -> None:
        request = AggregateRequest(metrics=('cost_usd', 'turn_active_ms'))

        assert AGGREGATOR.aggregate(create_tables(()), request).rows() == [(0.0, 0)]

    def test_a_session_has_no_numerator_for_an_unknown_value(
        self, partly_known_tables: UsageTables
    ) -> None:
        rows = AGGREGATOR.per_session(partly_known_tables, AMOUNTS)

        numerators = rows.select('session', *(f'{name}.numerator' for name in AMOUNTS))
        assert {row[0]: row[1:] for row in numerators.rows()} == {
            'known': (0.5, 1, 100, 3, 20, 5),
            'unknown': (None, None, None, None, 20, None),
            'absent': (0.5, 1, 0, 0, 0, 0),
        }
