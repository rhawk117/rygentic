"""The dimension columns of a fact table, joined or derived from the other saved tables."""

from typing import TYPE_CHECKING

import polars as pl

if TYPE_CHECKING:
    from rygentic_usagetool.aggregate.metrics import FactTable
    from rygentic_usagetool.store import UsageTables

TIME_COLUMN = 'time'
CONTEXT_BAND_STARTS = (50_000, 100_000, 150_001)
CONTEXT_BANDS = ('under 50k', '50k to 100k', '100k to 150k', 'over 150k')
CONTEXT_COLUMNS = ('input_tokens', 'cache_read_tokens', 'cache_write_tokens')


def select_time_column(table: FactTable) -> str:
    if table in ('responses', 'calls', 'hooks', 'events'):
        return 'at'

    if table == 'commits':
        return 'committed_at'

    return 'started_at'


def select_context_band(tokens: pl.Expr) -> pl.Expr:
    bands = tokens.bin_intervals(CONTEXT_BAND_STARTS, labels=CONTEXT_BANDS)
    return bands.cast(pl.String).alias('context_band')


def add_session_columns(facts: pl.DataFrame, sessions: pl.DataFrame) -> pl.DataFrame:
    places = sessions.select('session_id', 'repository', 'branch')
    unplaced_facts = facts.drop('repository', 'branch', strict=False)
    placed_facts = unplaced_facts.join(places, on='session_id', how='left', maintain_order='left')
    return placed_facts.with_columns(session=pl.col('session_id'))


def add_turn_columns(facts: pl.DataFrame, turns: pl.DataFrame) -> pl.DataFrame:
    prompts = turns.select('session_id', 'turn_id', 'trigger', 'command')
    return facts.join(prompts, on=['session_id', 'turn_id'], how='left', maintain_order='left')


def add_agent_type(facts: pl.DataFrame, agents: pl.DataFrame) -> pl.DataFrame:
    agent_types = agents.select('session_id', 'agent_id', 'agent_type')
    typed_facts = facts.join(
        agent_types, on=['session_id', 'agent_id'], how='left', maintain_order='left'
    )
    is_main = pl.col('agent_id').is_null()
    agent_type = pl.when(is_main).then(pl.lit('main')).otherwise(pl.col('agent_type'))
    return typed_facts.with_columns(agent_type=agent_type)


def add_call_context_band(calls: pl.DataFrame, responses: pl.DataFrame) -> pl.DataFrame:
    thread = pl.col('agent_id').fill_null('').alias('thread')
    contexts = responses.select(
        'session_id', thread, 'at', context_tokens=pl.sum_horizontal(CONTEXT_COLUMNS)
    )
    preceded_calls = (
        calls
        .with_columns(thread)
        .sort('at')
        .join_asof(
            contexts.sort('at'),
            on='at',
            by=['session_id', 'thread'],
            strategy='backward',
            check_sortedness=False,
        )
    )
    banded_calls = preceded_calls.with_columns(select_context_band(pl.col('context_tokens')))
    return banded_calls.drop('thread', 'context_tokens')


def add_dimensions(tables: UsageTables, table: FactTable) -> pl.DataFrame:
    facts = add_session_columns(getattr(tables, table), tables.sessions)
    if table in ('responses', 'calls'):
        facts = add_turn_columns(facts, tables.turns)

    if table in ('responses', 'calls', 'hooks', 'events'):
        facts = add_agent_type(facts, tables.agents)

    if table == 'responses':
        facts = facts.with_columns(select_context_band(pl.sum_horizontal(CONTEXT_COLUMNS)))

    if table == 'calls':
        facts = add_call_context_band(facts, tables.responses).with_columns(file='file_path')

    if table == 'hooks':
        facts = facts.with_columns(hook='name')

    time = pl.col(select_time_column(table))
    return facts.with_columns(
        time.alias(TIME_COLUMN),
        weekday=time.dt.weekday(),
        hour=time.dt.hour(),
    )
