from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.aggregate.aggregate import Aggregator
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.analyze.model import AnalysisOptions
from rygentic_usagetool.analyze.trends import TREND_METRICS, SessionTrends
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import build_call, build_session, build_source

if TYPE_CHECKING:
    from collections.abc import Sequence

    from _pytest.mark import ParameterSet
    from rygentic_usagetool.analyze.model import Trend, TrendVerdict
    from rygentic_usagetool.scope import CallStatus
    from rygentic_usagetool.store import UsageTables


def create_session_batch(session_id: str, cost: float | None, status: CallStatus) -> FactBatch:
    session = msgspec.structs.replace(build_session(session_id), cost_usd=cost)
    call = msgspec.structs.replace(build_call(session_id), status=status)
    return FactBatch(source=build_source(session_id), sessions=(session,), calls=(call,))


def create_period_tables(costs: Sequence[float | None], status: CallStatus = 'ok') -> UsageTables:
    return create_tables(
        create_session_batch(f's{index}', cost, status) for index, cost in enumerate(costs)
    )


def find_trend(trends: list[Trend], metric: str) -> Trend:
    return next(trend for trend in trends if trend.metric == metric)


@dataclass(slots=True, kw_only=True, frozen=True)
class CostChange:
    name: str
    previous_costs: tuple[float, ...]
    current_costs: tuple[float, ...]
    verdict: TrendVerdict

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name)


def cost_trend_verdict_cases() -> pytest.MarkDecorator:
    low = (1.0, 1.1, 1.2, 1.3, 1.4)
    high = (5.0, 5.1, 5.2, 5.3, 5.4)
    changes = [
        CostChange(name='rise', previous_costs=low, current_costs=high, verdict='up'),
        CostChange(name='fall', previous_costs=high, current_costs=low, verdict='down'),
        CostChange(name='same', previous_costs=low, current_costs=low, verdict='unclear'),
        CostChange(
            name='few-current',
            previous_costs=low,
            current_costs=high[:4],
            verdict='too_few_sessions',
        ),
        CostChange(
            name='few-previous',
            previous_costs=low[:4],
            current_costs=high,
            verdict='too_few_sessions',
        ),
    ]
    return pytest.mark.parametrize('change', [change.param for change in changes])


@pytest.fixture
def session_trends() -> SessionTrends:
    return SessionTrends(
        aggregator=Aggregator(catalog=create_metric_catalog()),
        options=AnalysisOptions(resamples=200),
    )


@pytest.fixture
def failing_tables() -> UsageTables:
    return create_period_tables([1.0] * 5, status='error')


@pytest.fixture
def passing_tables() -> UsageTables:
    return create_period_tables([1.0] * 6)


@pytest.fixture
def partly_priced_tables() -> UsageTables:
    return create_period_tables([2.0, 2.0, 2.0, 2.0, 2.0, None, None])


@pytest.fixture
def barely_priced_tables() -> UsageTables:
    return create_period_tables([2.0, 2.0, 2.0, 2.0, None, None, None])


class TestBuildTrends:
    def test_an_unknown_amount_is_left_out_of_the_mean_and_the_interval(
        self,
        session_trends: SessionTrends,
        partly_priced_tables: UsageTables,
        passing_tables: UsageTables,
    ) -> None:
        trends = session_trends.build_trends(partly_priced_tables, passing_tables)

        trend = find_trend(trends, 'cost_usd')
        assert (trend.previous, trend.current) == (1.0, 2.0)
        assert (trend.change_low, trend.change_high) == (1.0, 1.0)

    def test_only_sessions_with_an_amount_count_as_a_sample(
        self,
        session_trends: SessionTrends,
        barely_priced_tables: UsageTables,
        passing_tables: UsageTables,
    ) -> None:
        trends = session_trends.build_trends(barely_priced_tables, passing_tables)

        assert find_trend(trends, 'cost_usd').verdict == 'too_few_sessions'

    @cost_trend_verdict_cases()
    def test_the_interval_decides_the_verdict(
        self, session_trends: SessionTrends, change: CostChange
    ) -> None:
        current = create_period_tables(list(change.current_costs))
        previous = create_period_tables(list(change.previous_costs))

        trend = find_trend(session_trends.build_trends(current, previous), 'cost_usd')

        assert trend.verdict == change.verdict
        assert (trend.change_low is None) == (change.verdict == 'too_few_sessions')

    def test_an_amount_is_the_mean_per_session(
        self,
        session_trends: SessionTrends,
        failing_tables: UsageTables,
        passing_tables: UsageTables,
    ) -> None:
        trends = session_trends.build_trends(failing_tables, passing_tables)

        trend = find_trend(trends, 'cost_usd')
        assert (trend.previous, trend.current) == (1.0, 1.0)
        assert (trend.change_low, trend.change_high) == (0.0, 0.0)

    def test_a_rate_change_is_the_difference_of_the_rates(
        self,
        session_trends: SessionTrends,
        failing_tables: UsageTables,
        passing_tables: UsageTables,
    ) -> None:
        trends = session_trends.build_trends(failing_tables, passing_tables)

        trend = find_trend(trends, 'error_rate')
        assert (trend.change_low, trend.change_high, trend.verdict) == (1.0, 1.0, 'up')

    def test_an_empty_previous_period_has_too_few_sessions(
        self, session_trends: SessionTrends, passing_tables: UsageTables
    ) -> None:
        trends = session_trends.build_trends(passing_tables, create_tables(()))

        assert {(trend.previous, trend.verdict) for trend in trends} == {(None, 'too_few_sessions')}

    def test_a_metric_without_a_current_value_has_no_trend(
        self, session_trends: SessionTrends, passing_tables: UsageTables
    ) -> None:
        trends = session_trends.build_trends(passing_tables, passing_tables)

        measured = {trend.metric for trend in trends}
        assert set(TREND_METRICS) - measured == {'cache_hit_ratio', 'interruption_rate'}

    def test_without_a_previous_period_there_is_no_trend(
        self, session_trends: SessionTrends, passing_tables: UsageTables
    ) -> None:
        assert session_trends.build_trends(passing_tables, None) == []


class TestBuildDistributions:
    def test_an_unknown_amount_is_left_out(
        self, session_trends: SessionTrends, partly_priced_tables: UsageTables
    ) -> None:
        distributions = session_trends.build_distributions(partly_priced_tables)

        cost = next(item for item in distributions if item.metric == 'cost_usd')
        assert (cost.sessions, cost.p50) == (5, 2.0)

    def test_the_percentiles_are_over_sessions(self, session_trends: SessionTrends) -> None:
        tables = create_period_tables([1.0, 2.0, 3.0, 4.0, 5.0])

        distributions = session_trends.build_distributions(tables)

        cost = next(item for item in distributions if item.metric == 'cost_usd')
        assert (cost.unit, cost.sessions, cost.p50, cost.maximum) == ('usd', 5, 3.0, 5.0)
        assert (cost.p90, cost.p99) == pytest.approx((4.6, 4.96))

    def test_a_session_without_a_value_is_left_out(self, session_trends: SessionTrends) -> None:
        without_calls = FactBatch(source=build_source('quiet'), sessions=(build_session('quiet'),))
        tables = create_tables((create_session_batch('s1', 1.0, 'error'), without_calls))

        distributions = session_trends.build_distributions(tables)

        counted = {item.metric: item.sessions for item in distributions}
        assert (counted['error_rate'], counted['agents']) == (1, 2)
        assert 'interruption_rate' not in counted
