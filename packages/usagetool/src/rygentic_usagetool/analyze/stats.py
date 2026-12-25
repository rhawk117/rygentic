"""Bootstrap intervals, robust outlier scores and rank correlation over per-session numbers."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Self

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Iterator

    from numpy.typing import NDArray

type Values = NDArray[np.float64]
type Indexes = NDArray[np.int64]

OUTLIER_SCALE = 0.6745
MINIMUM_PAIRS = 2


@dataclass(slots=True, kw_only=True, frozen=True)
class BootstrapOptions:
    resamples: int = 2000
    seed: int = 0
    confidence: float = 0.95
    block_cells: int = 1_000_000

    @property
    def quantiles(self) -> tuple[float, float]:
        tail = (1 - self.confidence) / 2
        return tail, 1 - tail


@dataclass(slots=True, kw_only=True, frozen=True)
class Interval:
    low: float
    high: float


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionTotals:
    numerators: Values
    denominators: Values

    @property
    def size(self) -> int:
        return self.numerators.size

    @property
    def has_ratio(self) -> bool:
        return bool(self.denominators.sum() != 0)


def divide(numerators: Values, denominators: Values) -> Values:
    undefined = np.full(numerators.shape, np.nan)
    return np.divide(numerators, denominators, out=undefined, where=denominators != 0)


@dataclass(slots=True, kw_only=True, frozen=True)
class RankCodes:
    codes: Indexes
    distinct: int

    @classmethod
    def from_values(cls, values: Values) -> Self:
        distinct_values, codes = np.unique(values, return_inverse=True)
        return cls(codes=codes, distinct=distinct_values.size)

    def rank_resamples(self, indexes: Indexes) -> Values:
        resampled_codes = self.codes[indexes]
        rows = len(indexes)
        row_codes = resampled_codes + np.arange(rows)[:, np.newaxis] * self.distinct
        flat_counts = np.bincount(row_codes.ravel(), minlength=rows * self.distinct)
        counts = flat_counts.reshape(rows, self.distinct)
        code_ranks = np.cumsum(counts, axis=1) - (counts - 1) / 2
        return np.take_along_axis(code_ranks, resampled_codes, axis=1)


def correlate_rows(first: Values, second: Values) -> Values:
    first_offsets = first - first.mean(axis=1, keepdims=True)
    second_offsets = second - second.mean(axis=1, keepdims=True)
    spread = np.square(first_offsets).sum(axis=1) * np.square(second_offsets).sum(axis=1)
    return divide((first_offsets * second_offsets).sum(axis=1), np.sqrt(spread))


@dataclass(slots=True, kw_only=True, frozen=True)
class RankPairs:
    first: RankCodes
    second: RankCodes

    @classmethod
    def from_values(cls, first: Values, second: Values) -> Self:
        return cls(first=RankCodes.from_values(first), second=RankCodes.from_values(second))

    def correlate_resamples(self, indexes: Indexes) -> Values:
        first_ranks = self.first.rank_resamples(indexes)
        return correlate_rows(first_ranks, self.second.rank_resamples(indexes))


def correlate_ranks(first: Values, second: Values) -> float | None:
    if first.size < MINIMUM_PAIRS:
        return None

    pairs = RankPairs.from_values(first, second)
    correlation = pairs.correlate_resamples(np.arange(first.size)[np.newaxis, :]).item()
    return None if np.isnan(correlation) else correlation


def score_outliers(values: Values) -> Values:
    if not values.size:
        return np.zeros(values.shape)

    offsets = values - np.median(values)
    deviation = np.median(np.abs(offsets))
    if deviation == 0:
        return np.zeros(values.shape)

    return OUTLIER_SCALE * offsets / deviation


@dataclass(slots=True, kw_only=True, frozen=True)
class Bootstrap:
    options: BootstrapOptions = field(default_factory=BootstrapOptions)

    def draw_resamples(self, size: int, generator: np.random.Generator) -> Iterator[Indexes]:
        block_rows = max(1, self.options.block_cells // size)
        for start in range(0, self.options.resamples, block_rows):
            rows = min(block_rows, self.options.resamples - start)
            yield generator.integers(size, size=(rows, size))

    def resample_ratios(self, totals: SessionTotals, generator: np.random.Generator) -> Values:
        ratios = [
            divide(
                totals.numerators[indexes].sum(axis=1),
                totals.denominators[indexes].sum(axis=1),
            )
            for indexes in self.draw_resamples(totals.size, generator)
        ]
        return np.concatenate(ratios)

    def find_interval(self, estimates: Values) -> Interval | None:
        defined_estimates = estimates[np.isfinite(estimates)]
        if not defined_estimates.size:
            return None

        low, high = np.quantile(defined_estimates, self.options.quantiles)
        return Interval(low=float(low), high=float(high))

    def find_difference_interval(
        self, current: SessionTotals, previous: SessionTotals
    ) -> Interval | None:
        if not (current.has_ratio and previous.has_ratio):
            return None

        generator = np.random.default_rng(self.options.seed)
        current_ratios = self.resample_ratios(current, generator)
        return self.find_interval(current_ratios - self.resample_ratios(previous, generator))

    def find_correlation_interval(self, first: Values, second: Values) -> Interval | None:
        if first.size < MINIMUM_PAIRS:
            return None

        pairs = RankPairs.from_values(first, second)
        generator = np.random.default_rng(self.options.seed)
        resamples = self.draw_resamples(first.size, generator)
        return self.find_interval(np.concatenate(list(map(pairs.correlate_resamples, resamples))))
