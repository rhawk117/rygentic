import math

import polars as pl
import pytest
from rygentic_usagetool.analyze.insights import InsightRanking
from rygentic_usagetool.analyze.model import AnalysisOptions

from packages.usagetool.tests.records import STARTED_AT


@pytest.fixture
def ranking() -> InsightRanking:
    options = AnalysisOptions(insights_per_analysis=2)
    return InsightRanking(analysis='any', measures=('first', 'second'), options=options)


class TestBuildInsights:
    def test_the_first_measure_orders_and_the_limit_cuts(self, ranking: InsightRanking) -> None:
        findings = pl.DataFrame(
            {
                'subject': ['low', 'high', 'middle'],
                'sessions': [1, 12, 6],
                'first': [1, 3, 2],
                'second': [None, math.nan, 0.5],
            },
            strict=False,
        )

        insights = ranking.build_insights(findings)

        assert [(item.subject, item.confidence, item.measures) for item in insights] == [
            ('high', 'strong', {'first': 3.0}),
            ('middle', 'weak', {'first': 2.0, 'second': 0.5}),
        ]


class TestAttachExamples:
    def test_an_entry_without_uuid_is_no_example(self, ranking: InsightRanking) -> None:
        entries = pl.DataFrame({
            'key': ['a'] * 5,
            'session_id': ['s1', 's2', 's3', 's4', 's5'],
            'entry_uuid': [None, 'e2', 'e3', 'e4', 'e5'],
            'at': [STARTED_AT] * 5,
        })
        findings = ranking.attach_examples(pl.DataFrame({'key': ['a']}), entries, ['key'])

        assert findings['examples'].to_list() == [
            [{'session_id': f's{index}', 'entry_uuid': f'e{index}'} for index in (2, 3, 4)]
        ]
