"""How errors rise with the size of the context, and how often it was compacted."""

from dataclasses import dataclass
from itertools import chain, islice
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.aggregate.dimensions import add_dimensions
from rygentic_usagetool.analyze.insights import InsightRanking, count_sessions

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, Insight

BAND_MEASURES = ('error_rate', 'overall_error_rate', 'calls')
COMPACTION_MEASURES = ('compactions', 'mean_tokens_before', 'automatic_share')


@dataclass(slots=True, kw_only=True, frozen=True)
class ContextPressure:
    name: str = 'context_pressure'

    def find_band_insights(self, data: AnalysisInput) -> list[Insight]:
        metric = data.aggregator.find_metric('error_rate')
        error_rate = metric.numerator / metric.denominator
        calls = add_dimensions(data.current, 'calls')
        banded_calls = calls.filter(pl.col('context_band').is_not_null())
        bands = banded_calls.group_by('context_band').agg(
            count_sessions(), error_rate=error_rate, calls=pl.len()
        )
        findings = bands.with_columns(
            subject='context_band', overall_error_rate=pl.lit(calls.select(error_rate).item())
        )
        overall_rate = pl.col('overall_error_rate')
        standout_findings = findings.filter(
            overall_rate > 0, pl.col('error_rate') >= data.options.minimum_lift * overall_rate
        )
        errors = banded_calls.filter(pl.col('status') == 'error')
        ranking = InsightRanking(analysis=self.name, measures=BAND_MEASURES, options=data.options)
        return ranking.build_insights(
            ranking.attach_examples(standout_findings, errors, ['context_band'])
        )

    def find_compaction_insights(self, data: AnalysisInput) -> list[Insight]:
        events = data.current.events.filter(pl.col('kind') == 'compaction')
        compactions = events.with_columns(subject=pl.lit('compactions'))
        findings = compactions.group_by('subject').agg(
            count_sessions(),
            compactions=pl.len(),
            mean_tokens_before=pl.col('tokens_before').mean(),
            automatic_share=(pl.col('detail') == 'auto').mean(),
        )
        ranking = InsightRanking(
            analysis=self.name, measures=COMPACTION_MEASURES, options=data.options
        )
        return ranking.build_insights(ranking.attach_examples(findings, compactions, ['subject']))

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        insights = chain(self.find_compaction_insights(data), self.find_band_insights(data))
        return list(islice(insights, data.options.insights_per_analysis))
