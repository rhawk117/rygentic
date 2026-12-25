from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.analyze.model import AnalysisOptions
from rygentic_usagetool.analyze.outliers import Outliers
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import build_response
from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from rygentic_usagetool.store import UsageTables


@pytest.fixture
def uneven_tables() -> UsageTables:
    failures = (0, 1, 1, 2, 2, 10)
    batches = (
        create_session_batch(
            f's{session}',
            calls=tuple(
                create_call(f's{session}', index, status='error' if index < failed else 'ok')
                for index in range(10)
            ),
        )
        for session, failed in enumerate(failures)
    )
    return create_tables(batches)


@pytest.fixture
def token_heavy_tables() -> UsageTables:
    output_tokens = (10, 11, 12, 13, 14, 15, 16, 5000, 6000, 7000)
    batches = (
        create_session_batch(
            f's{session}',
            responses=(
                msgspec.structs.replace(build_response(f's{session}'), output_tokens=tokens),
            ),
            calls=tuple(
                create_call(f's{session}', index, status='error' if index < failed else 'ok')
                for index in range(10)
            ),
        )
        for session, (tokens, failed) in enumerate(
            zip(output_tokens, (10, 1, 1, 1, 2, 2, 2, 0, 0, 1), strict=True)
        )
    )
    return create_tables(batches)


class TestOutliers:
    def test_a_session_far_above_the_median_is_named_with_its_errors(
        self, uneven_tables: UsageTables
    ) -> None:
        [insight] = Outliers().analyze(create_input(uneven_tables))

        assert (insight.subject, insight.sessions) == ('s5 error_rate', 6)
        assert insight.confidence == 'weak'
        assert insight.measures == pytest.approx({'score': 11.4665, 'value': 1.0, 'median': 0.15})
        assert [example.entry_uuid for example in insight.examples] == ['s5-0', 's5-1', 's5-2']

    def test_each_metric_keeps_its_share_of_the_places(
        self, token_heavy_tables: UsageTables
    ) -> None:
        options = AnalysisOptions(insights_per_analysis=4)

        insights = Outliers().analyze(create_input(token_heavy_tables, options))

        assert [(item.subject, item.sessions, item.confidence) for item in insights] == [
            ('s9 output_tokens', 10, 'strong'),
            ('s0 error_rate', 10, 'strong'),
        ]

    def test_empty_tables_give_no_insight(self) -> None:
        assert Outliers().analyze(create_empty_input()) == []
