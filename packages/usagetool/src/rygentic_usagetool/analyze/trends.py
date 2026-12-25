"""How each session measure is spread in a period and how it changed since the one before."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np
import polars as pl

from rygentic_usagetool.analyze.model import AnalysisOptions, Distribution, Trend
from rygentic_usagetool.analyze.stats import Bootstrap, BootstrapOptions, SessionTotals

if TYPE_CHECKING:
    from rygentic_usagetool.aggregate.aggregate import Aggregator
    from rygentic_usagetool.analyze.model import TrendVerdict
    from rygentic_usagetool.analyze.stats import Interval
    from rygentic_usagetool.store import UsageTables

TREND_METRICS = (
    'cost_usd',
    'output_tokens',
    'cache_hit_ratio',
    'error_rate',
    'denial_rate',
    'interruption_rate',
    'turn_active_ms',
    'compactions',
    'agents',
)
DISTRIBUTION_QUANTILES = (0.5, 0.9, 0.99, 1.0)


def select_session_totals(rows: pl.DataFrame, metric: str) -> SessionTotals:
    valued_rows = rows.filter(pl.col(metric).is_not_null())
    numerators = valued_rows[f'{metric}.numerator']
    denominators = valued_rows[f'{metric}.denominator'].fill_null(1)
    return SessionTotals(
        numerators=numerators.cast(pl.Float64).to_numpy(),
        denominators=denominators.cast(pl.Float64).to_numpy(),
    )


def compute_ratio(totals: SessionTotals) -> float | None:
    if not totals.has_ratio:
        return None

    return float(totals.numerators.sum() / totals.denominators.sum())


def select_verdict(interval: Interval | None) -> TrendVerdict:
    if interval is None:
        return 'too_few_sessions'

    if interval.low > 0:
        return 'up'

    if interval.high < 0:
        return 'down'

    return 'unclear'


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionTrends:
    aggregator: Aggregator
    options: AnalysisOptions = field(default_factory=AnalysisOptions)

    def find_change(self, current: SessionTotals, previous: SessionTotals) -> Interval | None:
        if min(current.size, previous.size) < self.options.minimum_sessions:
            return None

        bootstrap_options = BootstrapOptions(
            resamples=self.options.resamples, seed=self.options.seed
        )
        bootstrap = Bootstrap(options=bootstrap_options)
        return bootstrap.find_difference_interval(current, previous)

    def build_trend(
        self, metric: str, rows: pl.DataFrame, previous_rows: pl.DataFrame
    ) -> Trend | None:
        current = select_session_totals(rows, metric)
        current_ratio = compute_ratio(current)
        if current_ratio is None:
            return None

        previous = select_session_totals(previous_rows, metric)
        interval = self.find_change(current, previous)
        return Trend(
            metric=metric,
            previous=compute_ratio(previous),
            current=current_ratio,
            change_low=None if interval is None else interval.low,
            change_high=None if interval is None else interval.high,
            verdict=select_verdict(interval),
        )

    def build_trends(self, current: UsageTables, previous: UsageTables | None) -> list[Trend]:
        if previous is None:
            return []

        rows = self.aggregator.per_session(current, TREND_METRICS)
        previous_rows = self.aggregator.per_session(previous, TREND_METRICS)
        trends = (self.build_trend(metric, rows, previous_rows) for metric in TREND_METRICS)
        return list(filter(None, trends))

    def build_distribution(self, metric: str, rows: pl.DataFrame) -> Distribution | None:
        values = rows[metric].drop_nulls().cast(pl.Float64).to_numpy()
        if not values.size:
            return None

        p50, p90, p99, maximum = np.quantile(values, DISTRIBUTION_QUANTILES).tolist()
        return Distribution(
            metric=metric,
            unit=self.aggregator.find_metric(metric).unit,
            sessions=values.size,
            p50=p50,
            p90=p90,
            p99=p99,
            maximum=maximum,
        )

    def build_distributions(self, current: UsageTables) -> list[Distribution]:
        rows = self.aggregator.per_session(current, TREND_METRICS)
        distributions = (self.build_distribution(metric, rows) for metric in TREND_METRICS)
        return list(filter(None, distributions))
