from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.analyze.model import AnalysisOptions, Distribution, rate_confidence
from rygentic_usagetool.analyze.stats import (
    Bootstrap,
    BootstrapOptions,
    SessionTotals,
    correlate_ranks,
    score_outliers,
)

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_usagetool.analyze.model import Confidence

BOOTSTRAP = Bootstrap(options=BootstrapOptions(resamples=200))


def build_totals(numerators: list[float], denominators: list[float]) -> SessionTotals:
    return SessionTotals(
        numerators=np.array(numerators, dtype=np.float64),
        denominators=np.array(denominators, dtype=np.float64),
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class ConfidenceBoundary:
    name: str
    sessions: int
    confidence: Confidence

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name)


def rate_confidence_boundary_cases(options: AnalysisOptions) -> pytest.MarkDecorator:
    minimum = options.minimum_sessions
    boundaries = [
        ConfidenceBoundary(name='too-few', sessions=minimum - 1, confidence='too_few_sessions'),
        ConfidenceBoundary(name='at-minimum', sessions=minimum, confidence='weak'),
        ConfidenceBoundary(name='below-double', sessions=2 * minimum - 1, confidence='weak'),
        ConfidenceBoundary(name='at-double', sessions=2 * minimum, confidence='strong'),
    ]
    return pytest.mark.parametrize('boundary', [boundary.param for boundary in boundaries])


def outlier_score_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'values',
        [pytest.param([], id='empty'), pytest.param([1.0, 1.0, 1.0, 9.0], id='no-deviation')],
    )


def rank_correlation_undefined_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'values',
        [pytest.param([1.0], id='one-session'), pytest.param([2.0, 2.0, 2.0], id='constant')],
    )


class TestRateConfidence:
    options = AnalysisOptions()

    @rate_confidence_boundary_cases(options)
    def test_the_sample_size_decides_the_confidence(self, boundary: ConfidenceBoundary) -> None:
        assert rate_confidence(boundary.sessions, self.options) == boundary.confidence


class TestDistribution:
    def test_it_survives_encoding(self) -> None:
        distribution = Distribution(
            metric='agents', unit='count', sessions=1, p50=1, p90=1, p99=1, maximum=1
        )

        encoded = msgspec.json.encode(distribution)

        assert msgspec.json.decode(encoded, type=Distribution) == distribution


class TestDifferenceInterval:
    def test_the_rate_is_the_sum_over_the_sum(self) -> None:
        current = build_totals([1, 9], [2, 18])
        previous = build_totals([0, 0], [1, 5])

        interval = BOOTSTRAP.find_difference_interval(current, previous)

        assert interval is not None
        assert (interval.low, interval.high) == (0.5, 0.5)

    def test_the_same_input_and_seed_give_the_same_interval(self) -> None:
        current = build_totals([1, 4, 2, 8], [10, 10, 10, 10])
        previous = build_totals([3, 3, 5], [10, 10, 10])

        first = BOOTSTRAP.find_difference_interval(current, previous)

        assert first == BOOTSTRAP.find_difference_interval(current, previous)

    def test_a_bounded_block_covers_every_resample(self) -> None:
        options = BootstrapOptions(resamples=7, block_cells=6)
        generator = np.random.default_rng(0)

        blocks = list(Bootstrap(options=options).draw_resamples(3, generator))

        assert [block.shape for block in blocks] == [(2, 3), (2, 3), (2, 3), (1, 3)]

    def test_a_side_without_a_rate_has_no_interval(self) -> None:
        current = build_totals([1], [2])

        assert BOOTSTRAP.find_difference_interval(current, build_totals([0], [0])) is None

    def test_resamples_without_a_rate_are_left_out(self) -> None:
        current = build_totals([0, 1], [0, 1])

        interval = BOOTSTRAP.find_difference_interval(current, build_totals([0], [1]))

        assert interval is not None
        assert (interval.low, interval.high) == (1.0, 1.0)


class TestScoreOutliers:
    def test_the_score_is_scaled_by_the_median_deviation(self) -> None:
        scores = score_outliers(np.array([1.0, 2.0, 3.0, 4.0, 100.0]))

        assert scores.tolist() == pytest.approx([-1.349, -0.6745, 0.0, 0.6745, 65.4265])

    @outlier_score_cases()
    def test_no_median_deviation_gives_no_outliers(self, values: list[float]) -> None:
        assert score_outliers(np.array(values)).tolist() == [0.0] * len(values)


class TestRankCorrelation:
    def test_ties_get_their_average_rank(self) -> None:
        first = np.array([1.0, 2.0, 2.0, 3.0])
        second = np.array([1.0, 2.0, 3.0, 4.0])

        assert correlate_ranks(first, second) == pytest.approx(4.5 / np.sqrt(4.5 * 5))

    @rank_correlation_undefined_cases()
    def test_nothing_that_varies_has_no_correlation(self, values: list[float]) -> None:
        constant = np.array(values)

        assert correlate_ranks(constant, constant) is None
        assert BOOTSTRAP.find_correlation_interval(constant, constant) is None

    @given(values=st.lists(st.integers(-100, 100), min_size=3, max_size=20, unique=True))
    def test_a_monotonic_pair_moves_together(self, values: list[int]) -> None:
        first = np.array(values, dtype=np.float64)

        interval = BOOTSTRAP.find_correlation_interval(first, first**3)

        assert correlate_ranks(first, first**3) == pytest.approx(1.0)
        assert interval is not None
        assert (interval.low, interval.high) == pytest.approx((1.0, 1.0))
