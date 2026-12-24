"""What one metric is: its table, its expressions and the dimensions that may split it."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    import polars as pl

type FactTable = Literal[
    'sessions', 'turns', 'responses', 'calls', 'agents', 'hooks', 'events', 'commits'
]
type Unit = Literal['count', 'ratio', 'tokens', 'usd', 'ms', 'lines', 'bytes']
type Direction = Literal['lower', 'higher', 'neutral']
type Bucket = Literal['day', 'week', 'month']
type Dimension = Literal[
    'repository',
    'branch',
    'session',
    'trigger',
    'command',
    'model',
    'effort',
    'agent_type',
    'tool',
    'program',
    'file',
    'skill',
    'plugin',
    'mcp_server',
    'error_kind',
    'hook',
    'context_band',
    'weekday',
    'hour',
]


@dataclass(slots=True, kw_only=True, frozen=True)
class Metric:
    name: str
    table: FactTable
    unit: Unit
    better: Direction
    numerator: pl.Expr
    denominator: pl.Expr | None
    dimensions: frozenset[Dimension]


@dataclass(slots=True, kw_only=True, frozen=True)
class MetricCatalog:
    metrics: tuple[Metric, ...]

    def find(self, name: str) -> Metric | None:
        return next((metric for metric in self.metrics if metric.name == name), None)
