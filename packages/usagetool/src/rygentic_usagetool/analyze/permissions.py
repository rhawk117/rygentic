"""Which calls are denied, why, and how large a share of each tool's calls that is."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.analyze.insights import InsightRanking, count_sessions, describe_call

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, Insight

DENIAL_KEYS = ('call_name', 'denial')
MEASURES = ('denials', 'denial_rate')


@dataclass(slots=True, kw_only=True, frozen=True)
class PermissionFriction:
    name: str = 'permission_friction'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        calls = data.current.calls.with_columns(call_name=describe_call())
        denied_calls = calls.filter(pl.col('status') == 'denied').with_columns(
            pl.col('denial').fill_null('unknown')
        )
        denials = denied_calls.group_by(DENIAL_KEYS).agg(count_sessions(), denials=pl.len())
        call_totals = calls.group_by('call_name').agg(calls=pl.len())
        findings = denials.join(call_totals, on='call_name').with_columns(
            subject=pl.format('{} ({})', *DENIAL_KEYS),
            denial_rate=pl.col('denials') / pl.col('calls'),
        )
        ranking = InsightRanking(analysis=self.name, measures=MEASURES, options=data.options)
        return ranking.build_insights(ranking.attach_examples(findings, denied_calls, DENIAL_KEYS))
