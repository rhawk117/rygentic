"""Calls that Claude tried again and again, each time after seeing the last one fail."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.analyze.insights import (
    InsightRanking,
    count_sessions,
    describe_call,
)

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, AnalysisOptions, Insight

CALL_KEYS = ('session_id', 'agent_id', 'tool', 'program', 'file_path')
MEASURES = ('loops', 'calls', 'minutes')
MILLISECONDS_PER_MINUTE = 60_000
SHORTEST_RETRY_MS = 1000


def follows_a_failure() -> pl.Expr:
    ends_at = pl.col('at') + pl.duration(milliseconds=pl.col('duration_ms').fill_null(0))
    last_end = ends_at.cum_max().shift(1).over(*CALL_KEYS, 'streak')
    return (pl.col('at') - last_end).dt.total_milliseconds() >= SHORTEST_RETRY_MS


def find_loops(calls: pl.DataFrame, options: AnalysisOptions) -> pl.DataFrame:
    is_success = pl.col('status') == 'ok'
    outcomes = calls.filter(pl.col('status').is_in(['ok', 'error'])).sort('at', maintain_order=True)
    numbered_outcomes = outcomes.with_columns(streak=is_success.cum_sum().over(CALL_KEYS))
    errors = numbered_outcomes.filter(is_success.not_()).with_columns(is_retry=follows_a_failure())
    idle_ms = options.idle_minutes * MILLISECONDS_PER_MINUTE
    waits_ms = pl.col('at').diff().dt.total_milliseconds().clip(upper_bound=idle_ms)
    last_call_ms = pl.col('duration_ms').last().fill_null(0)
    streaks = errors.group_by(*CALL_KEYS, 'streak', maintain_order=True).agg(
        calls=pl.len(),
        tries=1 + pl.col('is_retry').sum(),
        at=pl.col('at').first(),
        spent_ms=waits_ms.sum() + last_call_ms,
        entry_uuid=pl.col('entry_uuid').drop_nulls().first(),
    )
    return streaks.filter(pl.col('tries') >= options.loop_length).with_columns(
        subject=describe_call()
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class FailureLoops:
    name: str = 'failure_loops'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        loops = find_loops(data.current.calls, data.options)
        findings = loops.group_by('subject').agg(
            count_sessions(),
            loops=pl.len(),
            calls=pl.col('calls').sum(),
            minutes=pl.col('spent_ms').sum() / MILLISECONDS_PER_MINUTE,
        )
        ranking = InsightRanking(analysis=self.name, measures=MEASURES, options=data.options)
        return ranking.build_insights(ranking.attach_examples(findings, loops, ['subject']))
