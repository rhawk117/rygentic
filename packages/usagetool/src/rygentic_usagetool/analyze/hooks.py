"""What each hook costs in time, and how often it blocks or fails."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.analyze.insights import InsightRanking, count_sessions

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, Insight

MEASURES = ('total_seconds', 'runs', 'timed_share', 'blocked_share', 'failed_share')
MILLISECONDS_PER_SECOND = 1000


@dataclass(slots=True, kw_only=True, frozen=True)
class HookOverhead:
    name: str = 'hook_overhead'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        total_ms = data.aggregator.find_metric('hook_duration_ms').numerator
        findings = data.current.hooks.group_by(subject='name').agg(
            count_sessions(),
            total_seconds=total_ms / MILLISECONDS_PER_SECOND,
            runs=pl.len(),
            timed_share=pl.col('duration_ms').is_not_null().mean(),
            blocked_share=(pl.col('outcome') == 'blocked').mean(),
            failed_share=(pl.col('outcome') == 'failed').mean(),
        )
        ranking = InsightRanking(analysis=self.name, measures=MEASURES, options=data.options)
        return ranking.build_insights(findings)
