"""The files that were edited over and over within a session."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.analyze.insights import InsightRanking

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.model import AnalysisInput, Insight
    from rygentic_usagetool.store import UsageTables

EDIT_TOOLS = ('Edit', 'Write')
ATTEMPT_STATUSES = ('ok', 'error')
FILE_KEYS = ('repository', 'file_path')
MEASURES = ('edits', 'most_in_a_session', 'errors')


def select_edits(tables: UsageTables) -> pl.DataFrame:
    edits = tables.calls.filter(
        pl.col('tool').is_in(EDIT_TOOLS),
        pl.col('status').is_in(ATTEMPT_STATUSES),
        pl.col('file_path').is_not_null(),
    )
    places = tables.sessions.select('session_id', 'repository')
    return edits.join(places, on='session_id', how='left', maintain_order='left')


def describe_file(tables: UsageTables) -> pl.Expr:
    if tables.sessions['repository'].n_unique() > 1:
        return pl.concat_str(FILE_KEYS, separator='/').alias('subject')

    return pl.col('file_path').alias('subject')


@dataclass(slots=True, kw_only=True, frozen=True)
class FileChurn:
    name: str = 'file_churn'

    def analyze(self, data: AnalysisInput) -> list[Insight]:
        loop_length = data.options.loop_length
        edits = select_edits(data.current)
        session_edits = edits.group_by(*FILE_KEYS, 'session_id').agg(
            edits=pl.len(), errors=(pl.col('status') == 'error').sum()
        )
        is_churning = pl.col('edits') >= loop_length
        files = session_edits.group_by(FILE_KEYS).agg(
            sessions=is_churning.sum(),
            edits=pl.col('edits').sum(),
            most_in_a_session=pl.col('edits').max(),
            errors=pl.col('errors').sum(),
        )
        findings = files.filter(pl.col('sessions') > 0).with_columns(describe_file(data.current))
        churning_edits = edits.join(
            session_edits.filter(is_churning),
            on=[*FILE_KEYS, 'session_id'],
            how='semi',
            nulls_equal=True,
        )
        ranking = InsightRanking(analysis=self.name, measures=MEASURES, options=data.options)
        return ranking.build_insights(ranking.attach_examples(findings, churning_edits, FILE_KEYS))
