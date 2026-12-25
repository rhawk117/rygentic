from copy import replace
from datetime import timedelta
from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.aggregate.aggregate import AggregateRequest, Aggregator, DimensionFilter
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.errors import IncompatibleDimensionError, UnknownMetricError
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import (
    STARTED_AT,
    build_batch,
    build_call,
    build_session,
    build_source,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import CallStatus
    from rygentic_usagetool.store import UsageTables

AGGREGATOR = Aggregator(catalog=create_metric_catalog())


def create_call_batch(session_id: str, tool: str, statuses: list[CallStatus]) -> FactBatch:
    calls = tuple(
        msgspec.structs.replace(
            build_call(session_id), call_id=f'{session_id}-{index}', tool=tool, status=status
        )
        for index, status in enumerate(statuses)
    )
    return FactBatch(
        source=build_source(session_id), sessions=(build_session(session_id),), calls=calls
    )


@pytest.fixture
def mixed_tables() -> UsageTables:
    later = msgspec.structs.replace(build_session('s3'), started_at=STARTED_AT + timedelta(days=9))
    return create_tables((
        create_call_batch('s1', 'Bash', ['ok', 'error', 'error']),
        create_call_batch('s2', 'Read', ['ok']),
        replace(build_batch('s3'), sessions=(later,), calls=()),
    ))


class TestAggregate:
    def test_metrics_of_different_tables_are_joined_on_the_group(
        self, mixed_tables: UsageTables
    ) -> None:
        request = AggregateRequest(metrics=('calls', 'error_rate', 'turns'), by=('session',))

        rows = AGGREGATOR.aggregate(mixed_tables, request)

        assert rows.rows() == [
            ('s1', 3, pytest.approx(2 / 3), 0),
            ('s2', 1, 0.0, 0),
            ('s3', 0, None, 1),
        ]

    def test_a_rate_is_the_sum_of_numerators_over_the_sum_of_denominators(
        self, mixed_tables: UsageTables
    ) -> None:
        rows = AGGREGATOR.aggregate(mixed_tables, AggregateRequest(metrics=('error_rate',)))

        assert rows.rows() == [(0.5,)]

    def test_a_bucket_puts_the_rows_in_time_order(self, mixed_tables: UsageTables) -> None:
        request = AggregateRequest(metrics=('sessions',), bucket='week')

        rows = AGGREGATOR.aggregate(mixed_tables, request)

        assert rows.columns == ['bucket', 'sessions']
        assert rows['sessions'].to_list() == [2, 1]
        assert rows['bucket'].is_sorted()

    def test_the_limit_keeps_the_highest_of_the_first_metric(
        self, mixed_tables: UsageTables
    ) -> None:
        request = AggregateRequest(metrics=('calls',), by=('tool',), limit=1)

        assert AGGREGATOR.aggregate(mixed_tables, request).rows() == [('Bash', 3)]

    def test_a_filter_matches_any_of_its_values(self, mixed_tables: UsageTables) -> None:
        sessions = DimensionFilter(dimension='session', values=('s2', 's3'))
        request = AggregateRequest(metrics=('calls',), filters=(sessions,))

        assert AGGREGATOR.aggregate(mixed_tables, request).rows() == [(1,)]

    def test_no_facts_give_zero_amounts_and_no_rate(self) -> None:
        request = AggregateRequest(metrics=('calls', 'error_rate', 'cost_usd'))

        assert AGGREGATOR.aggregate(create_tables(()), request).rows() == [(0, None, 0.0)]

    @given(name=st.uuids().map(str))
    def test_an_unknown_metric_is_refused(self, name: str) -> None:
        with pytest.raises(UnknownMetricError):
            AGGREGATOR.aggregate(create_tables(()), AggregateRequest(metrics=(name,)))

    @pytest.mark.parametrize(
        'request_',
        [
            pytest.param(AggregateRequest(metrics=('cost_usd',), by=('tool',)), id='by'),
            pytest.param(
                AggregateRequest(
                    metrics=('cost_usd',),
                    filters=(DimensionFilter(dimension='tool', values=('Bash',)),),
                ),
                id='filter',
            ),
        ],
    )
    def test_a_dimension_a_metric_lacks_is_refused(self, request_: AggregateRequest) -> None:
        with pytest.raises(IncompatibleDimensionError):
            AGGREGATOR.aggregate(create_tables(()), request_)


@pytest.fixture
def twice_saved_tables() -> UsageTables:
    batch = create_call_batch('s1', 'Bash', ['ok'] * 6)
    other = msgspec.structs.replace(batch.source, source_id='transcript:other/s1')
    return create_tables((batch, replace(batch, source=other)))


class TestRepeatedSession:
    @pytest.mark.regression
    def test_its_calls_and_sessions_are_counted_once(self, twice_saved_tables: UsageTables) -> None:
        request = AggregateRequest(metrics=('calls', 'sessions'), by=('branch',))

        rows = AGGREGATOR.aggregate(twice_saved_tables, request)

        assert rows.rows() == [('main', 6, 1)]


class TestPerSession:
    def test_every_session_has_a_row(self, mixed_tables: UsageTables) -> None:
        rows = AGGREGATOR.per_session(mixed_tables, ['calls', 'error_rate'])

        assert rows.columns == [
            'session',
            'calls',
            'calls.numerator',
            'calls.denominator',
            'error_rate',
            'error_rate.numerator',
            'error_rate.denominator',
        ]
        assert rows.rows() == [
            ('s1', 3, 3, None, pytest.approx(2 / 3), 2, 3),
            ('s2', 1, 1, None, 0.0, 0, 1),
            ('s3', 0, 0, None, None, 0, 0),
        ]
