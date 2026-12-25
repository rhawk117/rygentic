"""Metrics computed per group of dimensions and time, or per session, from the saved facts."""

from dataclasses import dataclass
from functools import reduce
from itertools import chain
from operator import attrgetter
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.aggregate.dimensions import TIME_COLUMN, add_dimensions
from rygentic_usagetool.errors import IncompatibleDimensionError, UnknownMetricError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_usagetool.aggregate.metrics import (
        Bucket,
        Dimension,
        FactTable,
        Metric,
        MetricCatalog,
    )
    from rygentic_usagetool.store import UsageTables

BUCKET_COLUMN = 'bucket'
AGGREGATE_LIMIT = 50


@dataclass(slots=True, kw_only=True, frozen=True)
class DimensionFilter:
    dimension: Dimension
    values: tuple[str, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class AggregateRequest:
    metrics: tuple[str, ...]
    by: tuple[Dimension, ...] = ()
    bucket: Bucket | None = None
    filters: tuple[DimensionFilter, ...] = ()
    limit: int = AGGREGATE_LIMIT

    @property
    def dimensions(self) -> tuple[Dimension, ...]:
        return (*self.by, *map(attrgetter('dimension'), self.filters))

    @property
    def keys(self) -> list[str]:
        bucket_keys = [BUCKET_COLUMN] if self.bucket else []
        return list(chain(bucket_keys, self.by))


def select_matches(dimension_filter: DimensionFilter) -> pl.Expr:
    column = pl.col(dimension_filter.dimension).cast(pl.String)
    return column.is_in(dimension_filter.values)


def select_facts(tables: UsageTables, table: FactTable, request: AggregateRequest) -> pl.DataFrame:
    facts = add_dimensions(tables, table)
    if request.filters:
        facts = facts.filter(*map(select_matches, request.filters))

    if request.bucket:
        every = {'day': '1d', 'week': '1w', 'month': '1mo'}[request.bucket]
        facts = facts.with_columns(pl.col(TIME_COLUMN).dt.truncate(every).alias(BUCKET_COLUMN))

    return facts


def select_totals(metric: Metric) -> list[pl.Expr]:
    totals = [metric.numerator.alias(f'{metric.name}.numerator')]
    if metric.denominator is not None:
        totals.append(metric.denominator.alias(f'{metric.name}.denominator'))

    return totals


def select_row_count(table: FactTable) -> str:
    return f'{table}.rows'


def total_metrics(
    facts: pl.DataFrame, metrics: Sequence[Metric], keys: Sequence[str]
) -> pl.DataFrame:
    totals = list(chain.from_iterable(map(select_totals, metrics)))
    totals.append(pl.len().alias(select_row_count(metrics[0].table)))
    if not keys:
        return facts.select(totals)

    return facts.group_by(keys).agg(totals)


def select_value(metric: Metric) -> pl.Expr:
    numerator = pl.col(f'{metric.name}.numerator')
    if metric.denominator is None:
        return numerator.alias(metric.name)

    denominator = pl.col(f'{metric.name}.denominator')
    return pl.when(denominator != 0).then(numerator / denominator).alias(metric.name)


def fill_totals(metric: Metric) -> tuple[pl.Expr, pl.Expr]:
    total = f'{metric.name}.numerator'
    has_no_rows = pl.col(select_row_count(metric.table)).is_null()
    numerator = pl.when(has_no_rows).then(0).otherwise(pl.col(total)).alias(total)
    name = f'{metric.name}.denominator'
    if metric.denominator is None:
        return numerator, pl.lit(None, dtype=pl.Int64).alias(name)

    return numerator, pl.col(name).fill_null(0)


def find_incompatibility(
    metrics: Sequence[Metric], dimensions: Sequence[Dimension]
) -> IncompatibleDimensionError | None:
    return next(
        (
            IncompatibleDimensionError(metric=metric.name, dimension=dimension)
            for metric in metrics
            for dimension in dimensions
            if dimension not in metric.dimensions
        ),
        None,
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class GroupJoin:
    keys: Sequence[str]

    def join_groups(self, groups: pl.DataFrame, other_groups: pl.DataFrame) -> pl.DataFrame:
        return groups.join(other_groups, on=self.keys, how='full', coalesce=True, nulls_equal=True)


def join_totals(totals: Sequence[pl.DataFrame], keys: Sequence[str]) -> pl.DataFrame:
    if not keys:
        return pl.concat(totals, how='horizontal')

    return reduce(GroupJoin(keys=keys).join_groups, totals)


def order_rows(rows: pl.DataFrame, request: AggregateRequest) -> pl.DataFrame:
    if request.bucket:
        return rows.sort(request.keys)

    descending = [True, *(False for _ in request.by)]
    return rows.sort(request.metrics[0], *request.by, descending=descending, nulls_last=True)


@dataclass(slots=True, kw_only=True, frozen=True)
class Aggregator:
    catalog: MetricCatalog

    def find_metric(self, name: str) -> Metric:
        if metric := self.catalog.find(name):
            return metric

        known = tuple(map(attrgetter('name'), self.catalog.metrics))
        raise UnknownMetricError(name=name, known=known)

    def find_metrics(self, names: Sequence[str]) -> list[Metric]:
        return list(map(self.find_metric, dict.fromkeys(names)))

    def aggregate(self, tables: UsageTables, request: AggregateRequest) -> pl.DataFrame:
        metrics = self.find_metrics(request.metrics)
        if problem := find_incompatibility(metrics, request.dimensions):
            raise problem

        keys = request.keys
        totals = [
            total_metrics(
                select_facts(tables, table, request),
                [metric for metric in metrics if metric.table == table],
                keys,
            )
            for table in dict.fromkeys(map(attrgetter('table'), metrics))
        ]
        filled_totals = join_totals(totals, keys).with_columns(
            *chain.from_iterable(map(fill_totals, metrics))
        )
        rows = filled_totals.select(*keys, *map(select_value, metrics))
        return order_rows(rows, request).head(request.limit)

    def per_session(self, tables: UsageTables, metrics: Sequence[str]) -> pl.DataFrame:
        found_metrics = self.find_metrics(metrics)
        rows = tables.sessions.select(session='session_id')
        for table in dict.fromkeys(map(attrgetter('table'), found_metrics)):
            table_metrics = [metric for metric in found_metrics if metric.table == table]
            totals = total_metrics(add_dimensions(tables, table), table_metrics, ['session'])
            rows = rows.join(totals, on='session', how='left', maintain_order='left')

        filled_rows = rows.with_columns(*chain.from_iterable(map(fill_totals, found_metrics)))
        columns = chain.from_iterable(
            (select_value(metric), f'{metric.name}.numerator', f'{metric.name}.denominator')
            for metric in found_metrics
        )
        return filled_rows.select('session', *columns)
