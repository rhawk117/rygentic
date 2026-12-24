"""The steps every analysis shares: example entries, session counts, and the ranked insights."""

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import polars as pl

from rygentic_usagetool.analyze.model import EntryReference, Insight, rate_confidence

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from rygentic_usagetool.analyze.model import AnalysisOptions


def count_sessions() -> pl.Expr:
    return pl.col('session_id').n_unique().alias('sessions')


def describe_call() -> pl.Expr:
    return pl.concat_str(['tool', 'program'], separator=' ', ignore_nulls=True)


@dataclass(slots=True, kw_only=True, frozen=True)
class InsightRanking:
    analysis: str
    measures: tuple[str, ...]
    options: AnalysisOptions

    def attach_examples(
        self, findings: pl.DataFrame, entries: pl.DataFrame, keys: Sequence[str]
    ) -> pl.DataFrame:
        referenced_entries = entries.filter(pl.col('entry_uuid').is_not_null())
        ordered_entries = referenced_entries.sort('at', 'session_id', 'entry_uuid')
        reference = pl.struct('session_id', 'entry_uuid')
        examples = ordered_entries.group_by(keys, maintain_order=True).agg(
            reference.head(self.options.examples_per_insight).alias('examples')
        )
        return findings.join(examples, on=keys, how='left', nulls_equal=True, maintain_order='left')

    def build_insight(self, finding: Mapping[str, Any]) -> Insight:
        values = {name: finding[name] for name in self.measures}
        measures = {
            name: float(value)
            for name, value in values.items()
            if isinstance(value, (int, float)) and math.isfinite(value)
        }
        sessions = finding['sessions']
        return Insight(
            analysis=self.analysis,
            subject=str(finding['subject']),
            measures=measures,
            sessions=sessions,
            confidence=rate_confidence(sessions, self.options),
            examples=[EntryReference(**entry) for entry in finding.get('examples') or []],
        )

    def build_insights(self, findings: pl.DataFrame) -> list[Insight]:
        ranked_findings = findings.sort(
            self.measures[0], 'subject', descending=[True, False], nulls_last=True
        )
        first_findings = ranked_findings.head(self.options.insights_per_analysis)
        return list(map(self.build_insight, first_findings.iter_rows(named=True)))
