"""The report of a scope: its totals, spread, changes, insights and what they leave out."""

from dataclasses import dataclass, field, replace
from itertools import chain
from operator import attrgetter, methodcaller
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.aggregate.aggregate import AggregateRequest
from rygentic_usagetool.analyze.churn import FileChurn
from rygentic_usagetool.analyze.context import ContextPressure
from rygentic_usagetool.analyze.correlations import Correlations
from rygentic_usagetool.analyze.delegation import Delegation
from rygentic_usagetool.analyze.failures import FailureLoops
from rygentic_usagetool.analyze.hooks import HookOverhead
from rygentic_usagetool.analyze.model import AnalysisInput, AnalysisOptions, Coverage, Report
from rygentic_usagetool.analyze.outliers import Outliers
from rygentic_usagetool.analyze.permissions import PermissionFriction
from rygentic_usagetool.analyze.trends import SessionTrends
from rygentic_usagetool.errors import NoSessionsError
from rygentic_usagetool.scope import SessionScope

if TYPE_CHECKING:
    from rygentic_usagetool.aggregate.aggregate import Aggregator
    from rygentic_usagetool.analyze.model import Analysis
    from rygentic_usagetool.scope import Scope
    from rygentic_usagetool.store import UsageTables


def create_analyses() -> tuple[Analysis, ...]:
    return (
        FailureLoops(),
        FileChurn(),
        ContextPressure(),
        Delegation(),
        HookOverhead(),
        PermissionFriction(),
        Outliers(),
        Correlations(),
    )


def count_sessions(tables: UsageTables | None) -> int:
    return 0 if tables is None else tables.sessions['session_id'].n_unique()


def build_coverage(current: UsageTables, previous: UsageTables | None) -> Coverage:
    sessions = current.sessions
    deleted_sessions = sessions.filter(pl.col('has_transcript').not_())
    return Coverage(
        sessions=count_sessions(current),
        previous_sessions=count_sessions(previous),
        transcripts_deleted=deleted_sessions['session_id'].n_unique(),
        skipped_rows=int(current.sources['skipped_rows'].sum()),
        first_at=sessions.select(pl.col('started_at').min()).item(),
        last_at=sessions.select(pl.col('ended_at').max()).item(),
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class ReportWarnings:
    coverage: Coverage
    unknown_rows: int
    unpriced_sessions: int
    is_compared: bool
    options: AnalysisOptions

    @property
    def is_too_small(self) -> bool:
        smaller_period = min(self.coverage.sessions, self.coverage.previous_sessions)
        return self.is_compared and smaller_period < self.options.minimum_sessions

    def get_warnings(self) -> list[str]:
        coverage = self.coverage
        checks = (
            (
                coverage.skipped_rows,
                f'Rows that could not be decoded were skipped: {coverage.skipped_rows}.',
            ),
            (
                self.unknown_rows,
                f'Rows of unknown types were seen and left out: {self.unknown_rows}.',
            ),
            (
                coverage.transcripts_deleted,
                (
                    'Sessions with a deleted transcript, of which only the saved facts remain: '
                    f'{coverage.transcripts_deleted}.'
                ),
            ),
            (
                self.is_too_small,
                (
                    f'There are too few sessions to compare periods: {coverage.sessions} now and '
                    f'{coverage.previous_sessions} before, and each needs '
                    f'{self.options.minimum_sessions}.'
                ),
            ),
            (
                self.unpriced_sessions,
                (
                    'Sessions without a recorded cost, which the cost numbers leave out: '
                    f'{self.unpriced_sessions}.'
                ),
            ),
        )
        return [warning for is_due, warning in checks if is_due]


@dataclass(slots=True, kw_only=True, frozen=True)
class BuildReport:
    aggregator: Aggregator
    analyses: tuple[Analysis, ...]
    options: AnalysisOptions = field(default_factory=AnalysisOptions)

    def total_metrics(self, tables: UsageTables) -> dict[str, float]:
        names = tuple(map(attrgetter('name'), self.aggregator.catalog.metrics))
        rows = self.aggregator.aggregate(tables, AggregateRequest(metrics=names))
        totals = rows.row(0, named=True)
        return {name: float(value) for name, value in totals.items() if value is not None}

    def execute(self, tables: UsageTables, scope: Scope) -> Report:
        current = tables.within(scope)
        if current.sessions.is_empty():
            raise NoSessionsError(scope=scope)

        previous = None
        if not isinstance(scope, SessionScope):
            previous = tables.within(replace(scope, period=scope.period.previous))

        coverage = build_coverage(current, previous)
        warnings = ReportWarnings(
            coverage=coverage,
            unknown_rows=int(current.sources['unknown_types'].sum()),
            unpriced_sessions=current.sessions['cost_usd'].null_count(),
            is_compared=previous is not None,
            options=self.options,
        )
        session_trends = SessionTrends(aggregator=self.aggregator, options=self.options)
        data = AnalysisInput(
            current=current,
            previous=previous,
            aggregator=self.aggregator,
            options=self.options,
        )
        insights = map(methodcaller('analyze', data), self.analyses)
        return Report(
            coverage=coverage,
            totals=self.total_metrics(current),
            distributions=session_trends.build_distributions(current),
            trends=session_trends.build_trends(current, previous),
            insights=list(chain.from_iterable(insights)),
            warnings=warnings.get_warnings(),
        )
