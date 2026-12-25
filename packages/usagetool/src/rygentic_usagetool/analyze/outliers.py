"""The sessions whose cost, output, active time or error rate stands far above the rest."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.analyze.insights import InsightRanking
from rygentic_usagetool.analyze.stats import score_outliers

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, AnalysisOptions, Insight

OUTLIER_METRICS = ('cost_usd', 'output_tokens', 'turn_active_ms', 'error_rate')
OUTLIER_KEYS = ('session', 'metric')
MEASURES = ('score', 'value', 'median')


def find_outliers(rows: pl.DataFrame, metric: str, options: AnalysisOptions) -> pl.DataFrame:
    places = max(1, options.insights_per_analysis // len(OUTLIER_METRICS))
    valued_rows = rows.filter(pl.col(metric).is_not_null())
    values = valued_rows.select(
        'session', metric=pl.lit(metric), value=pl.col(metric).cast(pl.Float64)
    )
    scores = pl.Series('score', score_outliers(values['value'].to_numpy()))
    scored_sessions = values.with_columns(
        scores, median=pl.col('value').median(), sessions=pl.len()
    )
    outliers = scored_sessions.filter(pl.col('score') > options.outlier_score)
    return outliers.sort('score', 'session', descending=[True, False]).head(places)


@dataclass(slots=True, kw_only=True, frozen=True)
class Outliers:
    name: str = 'outliers'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        rows = data.aggregator.per_session(data.current, OUTLIER_METRICS)
        outliers = pl.concat([
            find_outliers(rows, metric, data.options) for metric in OUTLIER_METRICS
        ])
        findings = outliers.with_columns(subject=pl.format('{} {}', *OUTLIER_KEYS))
        errors = data.current.calls.filter(pl.col('status') == 'error').with_columns(
            session=pl.col('session_id'), metric=pl.lit('error_rate')
        )
        ranking = InsightRanking(analysis=self.name, measures=MEASURES, options=data.options)
        return ranking.build_insights(ranking.attach_examples(findings, errors, OUTLIER_KEYS))
