"""How much each agent type is delegated to, and how those runs end."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.aggregate.aggregate import AggregateRequest
from rygentic_usagetool.aggregate.dimensions import add_agent_type
from rygentic_usagetool.analyze.insights import InsightRanking, count_sessions

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, Insight

MEASURES = ('runs', 'unfinished_share', 'output_tokens', 'error_rate', 'median_minutes')
METRIC_MEASURES: frozendict[str, str] = frozendict({
    'agents': 'runs',
    'agent_unfinished_rate': 'unfinished_share',
    'output_tokens': 'output_tokens',
    'error_rate': 'error_rate',
})
MILLISECONDS_PER_MINUTE = 60_000


@dataclass(slots=True, kw_only=True, frozen=True)
class Delegation:
    name: str = 'delegation'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        request = AggregateRequest(
            metrics=tuple(METRIC_MEASURES),
            by=('agent_type',),
            limit=data.options.insights_per_analysis,
        )
        totals = data.aggregator.aggregate(data.current, request).rename(dict(METRIC_MEASURES))
        duration = pl.col('ended_at') - pl.col('started_at')
        runs = data.current.agents.group_by('agent_type').agg(
            count_sessions(),
            median_minutes=duration.dt.total_milliseconds().median() / MILLISECONDS_PER_MINUTE,
        )
        findings = totals.join(runs, on='agent_type', maintain_order='left').with_columns(
            subject='agent_type'
        )
        errors = data.current.calls.filter(
            pl.col('status') == 'error', pl.col('agent_id').is_not_null()
        )
        typed_errors = add_agent_type(errors, data.current.agents)
        ranking = InsightRanking(analysis=self.name, measures=MEASURES, options=data.options)
        return ranking.build_insights(
            ranking.attach_examples(findings, typed_errors, ['agent_type'])
        )
