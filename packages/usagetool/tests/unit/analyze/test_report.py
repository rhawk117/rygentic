from datetime import timedelta
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.aggregate.aggregate import Aggregator
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.analyze.model import AnalysisOptions
from rygentic_usagetool.analyze.report import BuildReport, create_analyses
from rygentic_usagetool.errors import NoSessionsError
from rygentic_usagetool.scope import EverythingScope, Period, SessionScope
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import STARTED_AT, build_batch, build_session, build_source
from packages.usagetool.tests.unit.analyze.inputs import create_session_batch

if TYPE_CHECKING:
    from rygentic_usagetool.store import UsageTables

WEEK = EverythingScope(period=Period(start=STARTED_AT, end=STARTED_AT + timedelta(days=7)))


@pytest.fixture
def build_report() -> BuildReport:
    return BuildReport(
        aggregator=Aggregator(catalog=create_metric_catalog()),
        analyses=create_analyses(),
        options=AnalysisOptions(resamples=200),
    )


@pytest.fixture
def gapped_tables() -> UsageTables:
    session = msgspec.structs.replace(build_session('s2'), cost_usd=None, has_transcript=False)
    source = msgspec.structs.replace(build_source('s2'), skipped_rows=2, unknown_types=3)
    gapped_batch = create_session_batch('s2', source=source, sessions=(session,))
    return create_tables((build_batch('s1'), gapped_batch))


@pytest.fixture
def clean_tables() -> UsageTables:
    return create_tables((build_batch('s1'),))


class TestBuildReport:
    def test_the_report_covers_the_scope(
        self, build_report: BuildReport, clean_tables: UsageTables
    ) -> None:
        report = build_report.execute(clean_tables, WEEK)

        coverage = report.coverage
        assert (coverage.sessions, coverage.previous_sessions) == (1, 0)
        assert (coverage.first_at, coverage.last_at) == (STARTED_AT, STARTED_AT)
        assert (report.totals['sessions'], report.totals['cost_usd']) == (1.0, 0.5)
        assert {trend.verdict for trend in report.trends} == {'too_few_sessions'}
        assert [insight.analysis for insight in report.insights] == [
            'context_pressure',
            'delegation',
            'hook_overhead',
        ]

    def test_each_gap_is_a_warning(
        self, build_report: BuildReport, gapped_tables: UsageTables
    ) -> None:
        report = build_report.execute(gapped_tables, WEEK)

        assert len(report.warnings) == 5
        assert report.coverage.skipped_rows == 2
        assert report.coverage.transcripts_deleted == 1
        assert report.warnings[-1].endswith('leave out: 1.')

    def test_a_session_has_no_previous_period(
        self, build_report: BuildReport, clean_tables: UsageTables
    ) -> None:
        report = build_report.execute(clean_tables, SessionScope(session_id='s1'))

        assert (report.trends, report.warnings) == ([], [])

    def test_a_scope_without_sessions_is_refused(self, build_report: BuildReport) -> None:
        with pytest.raises(NoSessionsError):
            build_report.execute(create_tables(()), WEEK)
