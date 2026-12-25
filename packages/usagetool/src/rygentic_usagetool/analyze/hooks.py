"""What each hook costs in time, how often it blocks or fails, and the calls it blocked."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.analyze.insights import InsightRanking, count_sessions

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, Insight
    from rygentic_usagetool.store import UsageTables

MEASURES = ('total_seconds', 'runs', 'timed_share', 'blocked_share', 'failed_share')
BLOCK_MEASURES = ('blocks', 'blocked_share')
CALL_KEYS = ('session_id', 'agent_id', 'tool')
MILLISECONDS_PER_SECOND = 1000


def find_blocks(tables: UsageTables) -> pl.DataFrame:
    agent_id = pl.col('agent_id').fill_null('')
    tool = pl.col('name').str.split(':').list.get(1, null_on_oob=True)
    blocks = tables.hooks.filter(pl.col('outcome') == 'blocked')
    calls = tables.calls.select(*CALL_KEYS, 'at', 'entry_uuid')
    return (
        blocks
        .with_columns(agent_id, tool=tool)
        .sort('at')
        .join_asof(
            calls.with_columns(agent_id).sort('at'),
            on='at',
            by=CALL_KEYS,
            check_sortedness=False,
        )
    )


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


@dataclass(slots=True, kw_only=True, frozen=True)
class HookBlocks:
    name: str = 'hook_blocks'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        blocks = find_blocks(data.current)
        blocked_hooks = blocks.group_by('name').agg(count_sessions(), blocks=pl.len())
        runs = data.current.hooks.group_by('name').agg(runs=pl.len())
        findings = blocked_hooks.join(runs, on='name').with_columns(
            subject='name', blocked_share=pl.col('blocks') / pl.col('runs')
        )
        ranking = InsightRanking(analysis=self.name, measures=BLOCK_MEASURES, options=data.options)
        blocked_calls = blocks.unique(['name', 'session_id', 'entry_uuid'], keep='first')
        return ranking.build_insights(ranking.attach_examples(findings, blocked_calls, ['name']))
