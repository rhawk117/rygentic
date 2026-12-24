"""The session measures that move together, with no claim about why."""

from dataclasses import dataclass
from itertools import combinations
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.analyze.insights import InsightRanking
from rygentic_usagetool.analyze.stats import Bootstrap, BootstrapOptions, correlate_ranks

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, AnalysisOptions, Insight

CORRELATED_METRICS = (
    'calls',
    'error_rate',
    'denial_rate',
    'interruption_rate',
    'cache_hit_ratio',
    'nested_call_share',
)
MINIMUM_STRENGTH = 0.3
MEASURES = ('strength', 'correlation', 'interval_low', 'interval_high')
FINDING_SCHEMA: frozendict[str, type[pl.DataType]] = frozendict({
    'subject': pl.String,
    'sessions': pl.Int64,
    **dict.fromkeys(MEASURES, pl.Float64),
})


@dataclass(slots=True, kw_only=True, frozen=True)
class PairCorrelation:
    rows: pl.DataFrame
    options: AnalysisOptions

    def find_correlation(self, pair: tuple[str, str]) -> dict[str, object] | None:
        paired_rows = self.rows.select(pair).drop_nulls()
        if paired_rows.height < self.options.minimum_sessions:
            return None

        first, second = (paired_rows[metric].cast(pl.Float64).to_numpy() for metric in pair)
        correlation = correlate_ranks(first, second)
        if correlation is None or abs(correlation) < MINIMUM_STRENGTH:
            return None

        bootstrap_options = BootstrapOptions(
            resamples=self.options.resamples, seed=self.options.seed
        )
        interval = Bootstrap(options=bootstrap_options).find_correlation_interval(first, second)
        if interval is None or interval.low <= 0 <= interval.high:
            return None

        return {
            'subject': ' and '.join(pair),
            'sessions': paired_rows.height,
            'strength': abs(correlation),
            'correlation': correlation,
            'interval_low': interval.low,
            'interval_high': interval.high,
        }


@dataclass(slots=True, kw_only=True, frozen=True)
class Correlations:
    name: str = 'correlations'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        rows = data.aggregator.per_session(data.current, CORRELATED_METRICS)
        pair_correlation = PairCorrelation(rows=rows, options=data.options)
        pairs = combinations(CORRELATED_METRICS, 2)
        correlations = filter(None, map(pair_correlation.find_correlation, pairs))
        findings = pl.DataFrame(list(correlations), schema=dict(FINDING_SCHEMA))
        ranking = InsightRanking(analysis=self.name, measures=MEASURES, options=data.options)
        return ranking.build_insights(findings)
