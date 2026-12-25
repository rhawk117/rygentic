"""The values an analysis takes and gives, and the confidence its sample size earns."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

import msgspec

from rygentic_usagetool.aggregate.metrics import Unit

if TYPE_CHECKING:
    from rygentic_usagetool.aggregate.aggregate import Aggregator
    from rygentic_usagetool.store import UsageTables

type TrendVerdict = Literal['up', 'down', 'unclear', 'too_few_sessions']
type Confidence = Literal['strong', 'weak', 'too_few_sessions']


class EntryReference(msgspec.Struct, frozen=True, kw_only=True):
    session_id: str
    entry_uuid: str


class Coverage(msgspec.Struct, frozen=True, kw_only=True):
    sessions: int
    previous_sessions: int
    transcripts_deleted: int
    skipped_rows: int
    first_at: datetime
    last_at: datetime


class Trend(msgspec.Struct, frozen=True, kw_only=True):
    metric: str
    previous: float | None
    current: float
    change_low: float | None
    change_high: float | None
    verdict: TrendVerdict


@dataclass(slots=True, kw_only=True, frozen=True)
class AnalysisOptions:
    minimum_sessions: int = 5
    outlier_score: float = 3.5
    loop_length: int = 3
    resamples: int = 2000
    seed: int = 0
    examples_per_insight: int = 3
    insights_per_analysis: int = 10
    idle_minutes: int = 5
    minimum_lift: float = 1.25


@dataclass(slots=True, kw_only=True, frozen=True)
class AnalysisInput:
    current: UsageTables
    previous: UsageTables | None
    aggregator: Aggregator
    options: AnalysisOptions


class Insight(msgspec.Struct, frozen=True, kw_only=True):
    analysis: str
    subject: str
    measures: dict[str, float]
    sessions: int
    confidence: Confidence
    examples: list[EntryReference]


@runtime_checkable
class Analysis(Protocol):
    @property
    def name(self) -> str: ...

    def analyze(self, data: AnalysisInput) -> list[Insight]: ...


class Distribution(msgspec.Struct, frozen=True, kw_only=True):
    metric: str
    unit: Unit
    sessions: int
    p50: float
    p90: float
    p99: float
    maximum: float


class Report(msgspec.Struct, frozen=True, kw_only=True):
    coverage: Coverage
    totals: dict[str, float]
    distributions: list[Distribution]
    trends: list[Trend]
    insights: list[Insight]
    warnings: list[str]


def rate_confidence(sessions: int, options: AnalysisOptions) -> Confidence:
    if sessions < options.minimum_sessions:
        return 'too_few_sessions'

    if sessions < 2 * options.minimum_sessions:
        return 'weak'

    return 'strong'
