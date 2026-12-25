from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.store import create_tables

if TYPE_CHECKING:
    from rygentic_usagetool.aggregate.metrics import Dimension, FactTable, Metric

CATALOG = create_metric_catalog()

METRIC_NAMES: dict[FactTable, str] = {
    'sessions': 'sessions cost_usd lines_added lines_removed',
    'turns': 'turns interruption_rate turn_active_ms',
    'responses': (
        'responses input_tokens output_tokens cache_read_tokens cache_write_tokens cache_hit_ratio'
    ),
    'calls': 'calls error_rate denial_rate nested_call_share call_duration_ms result_bytes',
    'agents': 'agents agent_unfinished_rate',
    'hooks': 'hook_runs hook_failure_rate hook_duration_ms',
    'events': 'compactions api_errors pushes pull_requests',
}
SHARED = 'repository branch session weekday hour'
TABLE_DIMENSIONS: dict[FactTable, str] = {
    'sessions': SHARED,
    'turns': f'{SHARED} trigger command',
    'responses': f'{SHARED} trigger command agent_type model effort context_band',
    'calls': (
        f'{SHARED} trigger command agent_type tool program file skill plugin mcp_server '
        'error_kind context_band'
    ),
    'agents': f'{SHARED} agent_type model',
    'hooks': f'{SHARED} agent_type hook',
    'events': f'{SHARED} agent_type',
}
RATIOS_AND_MEANS = frozenset({
    'interruption_rate',
    'cache_hit_ratio',
    'error_rate',
    'denial_rate',
    'nested_call_share',
    'call_duration_ms',
    'agent_unfinished_rate',
    'hook_failure_rate',
})


def metric_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'metric', [pytest.param(metric, id=metric.name) for metric in CATALOG.metrics]
    )


def table_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize('table', [pytest.param(name, id=name) for name in METRIC_NAMES])


class TestMetricCatalog:
    @table_cases()
    def test_each_table_has_its_metrics_and_dimensions(self, table: FactTable) -> None:
        metrics = [metric for metric in CATALOG.metrics if metric.table == table]
        dimensions: set[Dimension] = set().union(*(metric.dimensions for metric in metrics))

        assert [metric.name for metric in metrics] == METRIC_NAMES[table].split()
        assert dimensions == set(TABLE_DIMENSIONS[table].split())
        assert all(metric.dimensions == dimensions for metric in metrics)

    @metric_cases()
    def test_only_a_ratio_or_a_mean_has_a_denominator(self, metric: Metric) -> None:
        assert (metric.denominator is not None) == (metric.name in RATIOS_AND_MEANS)

    @metric_cases()
    def test_the_expressions_run_on_empty_tables(self, metric: Metric) -> None:
        table = getattr(create_tables(()), metric.table)
        expressions = [metric.numerator.alias('numerator')]
        if metric.denominator is not None:
            expressions.append(metric.denominator.alias('denominator'))

        totals = table.select(expressions)

        assert totals.row(0) == (0,) * len(expressions)

    def test_an_unknown_name_is_not_found(self) -> None:
        assert not CATALOG.find('costs')
