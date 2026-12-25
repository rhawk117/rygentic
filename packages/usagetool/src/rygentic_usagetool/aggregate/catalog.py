"""The one definition of every metric, grouped by the fact table it reads."""

from copy import replace
from itertools import chain
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.aggregate.metrics import Metric, MetricCatalog

if TYPE_CHECKING:
    from rygentic_usagetool.aggregate.metrics import Dimension

SHARED_DIMENSIONS: frozenset[Dimension] = frozenset({
    'repository',
    'branch',
    'session',
    'weekday',
    'hour',
})
PROMPT_DIMENSIONS: frozenset[Dimension] = frozenset({*SHARED_DIMENSIONS, 'trigger', 'command'})
RESPONSE_DIMENSIONS: frozenset[Dimension] = frozenset({
    *PROMPT_DIMENSIONS,
    'agent_type',
    'model',
    'effort',
    'context_band',
})
CALL_DIMENSIONS: frozenset[Dimension] = frozenset({
    *PROMPT_DIMENSIONS,
    'agent_type',
    'tool',
    'program',
    'file',
    'skill',
    'plugin',
    'mcp_server',
    'error_kind',
    'context_band',
})
AGENT_DIMENSIONS: frozenset[Dimension] = frozenset({*SHARED_DIMENSIONS, 'agent_type', 'model'})
HOOK_DIMENSIONS: frozenset[Dimension] = frozenset({*SHARED_DIMENSIONS, 'agent_type', 'hook'})
EVENT_DIMENSIONS: frozenset[Dimension] = frozenset({*SHARED_DIMENSIONS, 'agent_type'})


def sum_known(column: str) -> pl.Expr:
    values = pl.col(column)
    return pl.when((pl.len() == 0) | (values.count() > 0)).then(values.sum())


def create_session_metrics() -> tuple[Metric, ...]:
    sessions = Metric(
        name='sessions',
        table='sessions',
        unit='count',
        better='neutral',
        numerator=pl.len(),
        denominator=None,
        dimensions=SHARED_DIMENSIONS,
    )
    return (
        sessions,
        replace(
            sessions,
            name='cost_usd',
            unit='usd',
            better='lower',
            numerator=sum_known('cost_usd'),
        ),
        replace(sessions, name='lines_added', unit='lines', numerator=sum_known('lines_added')),
        replace(sessions, name='lines_removed', unit='lines', numerator=sum_known('lines_removed')),
    )


def create_turn_metrics() -> tuple[Metric, ...]:
    turns = Metric(
        name='turns',
        table='turns',
        unit='count',
        better='neutral',
        numerator=pl.len(),
        denominator=None,
        dimensions=PROMPT_DIMENSIONS,
    )
    return (
        turns,
        replace(
            turns,
            name='interruption_rate',
            unit='ratio',
            better='lower',
            numerator=pl.col('was_interrupted').sum(),
            denominator=pl.len(),
        ),
        replace(
            turns,
            name='turn_active_ms',
            unit='ms',
            better='lower',
            numerator=sum_known('active_ms'),
        ),
    )


def create_response_metrics() -> tuple[Metric, ...]:
    responses = Metric(
        name='responses',
        table='responses',
        unit='count',
        better='neutral',
        numerator=pl.len(),
        denominator=None,
        dimensions=RESPONSE_DIMENSIONS,
    )
    token_names = ('input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_write_tokens')
    token_totals = (
        replace(responses, name=name, unit='tokens', numerator=pl.col(name).sum())
        for name in token_names
    )
    input_columns = ('input_tokens', 'cache_read_tokens', 'cache_write_tokens')
    cache_hit_ratio = replace(
        responses,
        name='cache_hit_ratio',
        unit='ratio',
        better='higher',
        numerator=pl.col('cache_read_tokens').sum(),
        denominator=pl.sum_horizontal(input_columns).sum(),
    )
    return (responses, *token_totals, cache_hit_ratio)


def create_call_metrics() -> tuple[Metric, ...]:
    calls = Metric(
        name='calls',
        table='calls',
        unit='count',
        better='neutral',
        numerator=pl.len(),
        denominator=None,
        dimensions=CALL_DIMENSIONS,
    )
    share = replace(calls, unit='ratio', better='lower', denominator=pl.len())
    return (
        calls,
        replace(share, name='error_rate', numerator=(pl.col('status') == 'error').sum()),
        replace(share, name='denial_rate', numerator=(pl.col('status') == 'denied').sum()),
        replace(
            share,
            name='nested_call_share',
            better='neutral',
            numerator=pl.col('is_nested').sum(),
        ),
        replace(
            calls,
            name='call_duration_ms',
            unit='ms',
            better='lower',
            numerator=sum_known('duration_ms'),
            denominator=pl.col('duration_ms').count(),
        ),
        replace(calls, name='result_bytes', unit='bytes', numerator=pl.col('result_bytes').sum()),
    )


def create_agent_metrics() -> tuple[Metric, ...]:
    agents = Metric(
        name='agents',
        table='agents',
        unit='count',
        better='neutral',
        numerator=pl.len(),
        denominator=None,
        dimensions=AGENT_DIMENSIONS,
    )
    return (
        agents,
        replace(
            agents,
            name='agent_unfinished_rate',
            unit='ratio',
            better='lower',
            numerator=pl.col('is_finished').not_().sum(),
            denominator=pl.len(),
        ),
    )


def create_hook_metrics() -> tuple[Metric, ...]:
    hook_runs = Metric(
        name='hook_runs',
        table='hooks',
        unit='count',
        better='neutral',
        numerator=pl.len(),
        denominator=None,
        dimensions=HOOK_DIMENSIONS,
    )
    return (
        hook_runs,
        replace(
            hook_runs,
            name='hook_failure_rate',
            unit='ratio',
            better='lower',
            numerator=pl.col('outcome').is_in(['blocked', 'failed']).sum(),
            denominator=pl.len(),
        ),
        replace(
            hook_runs,
            name='hook_duration_ms',
            unit='ms',
            better='lower',
            numerator=sum_known('duration_ms'),
        ),
    )


def create_event_metrics() -> tuple[Metric, ...]:
    compactions = Metric(
        name='compactions',
        table='events',
        unit='count',
        better='lower',
        numerator=(pl.col('kind') == 'compaction').sum(),
        denominator=None,
        dimensions=EVENT_DIMENSIONS,
    )
    return (
        compactions,
        replace(compactions, name='api_errors', numerator=(pl.col('kind') == 'api_error').sum()),
        replace(
            compactions,
            name='pushes',
            better='neutral',
            numerator=(pl.col('kind') == 'push').sum(),
        ),
        replace(
            compactions,
            name='pull_requests',
            better='neutral',
            numerator=(pl.col('kind') == 'pull_request').sum(),
        ),
    )


def create_metric_catalog() -> MetricCatalog:
    metrics = chain(
        create_session_metrics(),
        create_turn_metrics(),
        create_response_metrics(),
        create_call_metrics(),
        create_agent_metrics(),
        create_hook_metrics(),
        create_event_metrics(),
    )
    return MetricCatalog(metrics=tuple(metrics))
