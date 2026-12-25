from typing import TYPE_CHECKING

import numpy as np
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_usagetool.analyze.stats import (
    Bootstrap,
    BootstrapOptions,
    SessionTotals,
    correlate_ranks,
    score_outliers,
)

if TYPE_CHECKING:
    from rygentic_usagetool.analyze.stats import Interval, Values


def build_values(numbers: list[int]) -> Values:
    return np.array(numbers, dtype=np.float64)


def build_totals(sessions: list[tuple[int, int]]) -> SessionTotals:
    numerators, denominators = zip(*sessions, strict=True)
    return SessionTotals(
        numerators=build_values(list(numerators)), denominators=build_values(list(denominators))
    )


def build_bootstrap(seed: int, confidence: float, resamples: int = 200) -> Bootstrap:
    options = BootstrapOptions(resamples=resamples, seed=seed, confidence=confidence)
    return Bootstrap(options=options)


ROUNDING = 1e-9
seeds = st.integers(min_value=0, max_value=2**32)
confidences = st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False)
counts = st.integers(min_value=0, max_value=100)
rated_sessions = st.tuples(counts, st.integers(min_value=1, max_value=100))
groups = st.builds(
    list.__add__,
    st.lists(rated_sessions, min_size=1, max_size=1),
    st.lists(st.tuples(counts, counts), max_size=15),
).map(build_totals)
bootstraps = st.builds(
    Bootstrap,
    options=st.builds(
        BootstrapOptions,
        resamples=st.just(200),
        seed=seeds,
    ),
)
numbers = st.integers(min_value=-1000, max_value=1000)
paired_values = st.lists(st.tuples(numbers, numbers), min_size=2, max_size=20)


class TestDifferenceInterval:
    def find_defined_interval(
        self, bootstrap: Bootstrap, current: SessionTotals, previous: SessionTotals
    ) -> Interval:
        interval = bootstrap.find_difference_interval(current, previous)
        assert interval is not None
        return interval

    @given(bootstrap=bootstraps, group=groups)
    def test_a_group_compared_with_itself_has_an_interval_around_zero(
        self, bootstrap: Bootstrap, group: SessionTotals
    ) -> None:
        interval = self.find_defined_interval(bootstrap, group, group)

        assert interval.low <= 0 <= interval.high

    @given(bootstrap=bootstraps, current=groups, previous=groups)
    def test_the_same_seed_repeats_the_interval(
        self, bootstrap: Bootstrap, current: SessionTotals, previous: SessionTotals
    ) -> None:
        interval = self.find_defined_interval(bootstrap, current, previous)

        repeated = Bootstrap(options=bootstrap.options)

        assert repeated.find_difference_interval(current, previous) == interval

    @given(
        bootstrap=bootstraps,
        current=groups,
        previous=groups,
        growth=st.integers(min_value=-1000, max_value=1000),
    )
    def test_a_growth_of_the_current_rate_moves_both_bounds_by_it(
        self, bootstrap: Bootstrap, current: SessionTotals, previous: SessionTotals, growth: int
    ) -> None:
        interval = self.find_defined_interval(bootstrap, current, previous)
        grown = SessionTotals(
            numerators=current.numerators + growth * current.denominators,
            denominators=current.denominators,
        )

        moved = self.find_defined_interval(bootstrap, grown, previous)

        assert moved.low == pytest.approx(interval.low + growth, abs=ROUNDING)
        assert moved.high == pytest.approx(interval.high + growth, abs=ROUNDING)

    @given(seed=seeds, current=groups, previous=groups, first=confidences, second=confidences)
    def test_a_lower_confidence_gives_an_interval_inside_a_higher_one(
        self,
        seed: int,
        current: SessionTotals,
        previous: SessionTotals,
        first: float,
        second: float,
    ) -> None:
        narrow, wide = (
            self.find_defined_interval(build_bootstrap(seed, confidence), current, previous)
            for confidence in sorted((first, second))
        )

        assert narrow.low <= narrow.high + ROUNDING
        assert wide.low <= narrow.low + ROUNDING
        assert narrow.high <= wide.high + ROUNDING

    @given(seed=seeds)
    @example(seed=0).via('a 40 percent interval keeps only the middle one of three rates')
    def test_a_lower_confidence_can_give_a_strictly_narrower_interval(self, seed: int) -> None:
        current = build_totals([(0, 1), (1, 1)])
        previous = build_totals([(0, 1)])

        narrow, wide = (
            self.find_defined_interval(
                build_bootstrap(seed, confidence, resamples=2000), current, previous
            )
            for confidence in (0.4, 0.9)
        )

        assert narrow.high - narrow.low < wide.high - wide.low


class TestOutlierScores:
    @given(
        values=st.lists(numbers, min_size=1, max_size=20),
        scale=st.integers(min_value=1, max_value=1000),
        shift=numbers,
    )
    def test_a_shift_and_a_positive_scale_keep_the_scores(
        self, values: list[int], scale: int, shift: int
    ) -> None:
        original = build_values(values)

        moved = score_outliers(original * scale + shift)

        np.testing.assert_allclose(moved, score_outliers(original), rtol=1e-9)

    @given(value=numbers, size=st.integers(min_value=0, max_value=20))
    def test_equal_values_give_no_outliers(self, value: int, size: int) -> None:
        scores = score_outliers(build_values([value] * size))

        assert scores.size == size
        assert not np.any(scores)


class TestRankCorrelation:
    @given(pairs=paired_values)
    @example(pairs=[(0, 1), (1, 0)]).via('two sessions are enough for a correlation')
    def test_it_is_symmetric_and_stays_within_one(self, pairs: list[tuple[int, int]]) -> None:
        sides = [list(side) for side in zip(*pairs, strict=True)]
        first, second = map(build_values, sides)
        both_vary = all(len(set(side)) > 1 for side in sides)

        correlation = correlate_ranks(first, second)
        swapped = correlate_ranks(second, first)

        assert swapped == pytest.approx(correlation)
        assert (correlation is not None) == both_vary
        assert correlation is None or -1 <= correlation <= 1

    @given(pairs=paired_values, data=st.data())
    def test_an_increasing_transformation_of_either_side_keeps_it(
        self, pairs: list[tuple[int, int]], data: st.DataObject
    ) -> None:
        sides = [list(side) for side in zip(*pairs, strict=True)]
        correlation = correlate_ranks(*map(build_values, sides))

        transformed = list(map(build_values, sides))
        index = data.draw(st.sampled_from((0, 1)))
        distinct = sorted(set(sides[index]))
        size = len(distinct)
        images = data.draw(st.lists(numbers, min_size=size, max_size=size, unique=True))
        image_of = dict(zip(distinct, sorted(images), strict=True))
        transformed[index] = build_values([image_of[value] for value in sides[index]])

        assert correlate_ranks(*transformed) == pytest.approx(correlation)
