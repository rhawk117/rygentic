from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from functools import partial
from itertools import chain
from operator import attrgetter
from typing import TYPE_CHECKING, Any

import msgspec
import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from rygentic_usagetool.aggregate.aggregate import AggregateRequest, Aggregator
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import (
    STARTED_AT,
    build_agent,
    build_call,
    build_event,
    build_hook,
    build_response,
    build_session,
    build_source,
    build_turn,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    import polars as pl
    from rygentic_usagetool.aggregate.metrics import Dimension, Metric
    from rygentic_usagetool.ingest.records import (
        AgentRecord,
        CallRecord,
        HookRecord,
        ResponseRecord,
        TurnRecord,
    )

AGGREGATOR = Aggregator(catalog=create_metric_catalog())
METRICS = AGGREGATOR.catalog.metrics
AMOUNT_METRICS = tuple(metric for metric in METRICS if metric.denominator is None)
RATE_METRICS = tuple(metric for metric in METRICS if metric.denominator is not None)
EVERY_NAME = tuple(metric.name for metric in METRICS)
EVERY_DIMENSION = tuple(sorted(set().union(*(metric.dimensions for metric in AMOUNT_METRICS))))

SESSION_IDS = ('s1', 's2', 's3')

amounts = st.none() | st.integers(min_value=0, max_value=1000)
tokens = st.just(0) | st.integers(min_value=0, max_value=200_000)
moments = st.sampled_from(tuple(STARTED_AT + timedelta(hours=hours) for hours in (0, 1, 25, 200)))


@st.composite
def build_variants[Record: msgspec.Struct](
    draw: st.DrawFn,
    record: Record,
    changes: Mapping[str, st.SearchStrategy[object]],
    id_field: str | None = None,
) -> tuple[Record, ...]:
    drawn = draw(st.lists(st.fixed_dictionaries(changes), max_size=3))
    if id_field is not None:
        base = getattr(record, id_field)
        drawn = [change | {id_field: f'{base}-{index}'} for index, change in enumerate(drawn)]

    return tuple(msgspec.structs.replace(record, **change) for change in drawn)


references = {
    'turn_id': st.sampled_from((None, 'turn-0', 'turn-1')),
    'agent_id': st.sampled_from((None, 'agent-0', 'agent-1')),
    'at': moments,
}
turn_changes = {
    'trigger': st.sampled_from(('human', 'headless')),
    'command': st.sampled_from((None, 'commit')),
    'active_ms': amounts,
    'was_interrupted': st.booleans(),
    'started_at': moments,
}
token_columns = ('input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_write_tokens')
response_changes = {
    **references,
    **dict.fromkeys(token_columns, tokens),
    'model': st.sampled_from(('large', 'small')),
    'effort': st.sampled_from((None, 'high')),
}
call_changes = {
    **references,
    'tool': st.sampled_from(('Bash', 'Read')),
    'program': st.sampled_from((None, 'git')),
    'skill': st.sampled_from((None, 'review')),
    'plugin': st.sampled_from((None, 'cookbook')),
    'mcp_server': st.sampled_from((None, 'facts')),
    'file_path': st.sampled_from((None, 'main.py')),
    'error_kind': st.sampled_from((None, 'timeout')),
    'status': st.sampled_from(('ok', 'error', 'denied')),
    'is_nested': st.booleans(),
    'duration_ms': amounts,
    'result_bytes': st.integers(min_value=0, max_value=1000),
}
agent_changes = {
    'agent_type': st.sampled_from(('Explore', 'Plan')),
    'model': st.sampled_from((None, 'small')),
    'is_finished': st.booleans(),
}
hook_changes = {
    'at': moments,
    'agent_id': references['agent_id'],
    'name': st.sampled_from(('guard', 'format')),
    'outcome': st.sampled_from(('success', 'blocked', 'failed', 'cancelled')),
    'duration_ms': amounts,
}
event_changes = {
    'at': moments,
    'agent_id': references['agent_id'],
    'kind': st.sampled_from(('interruption', 'api_error', 'compaction', 'push', 'pull_request')),
}


@st.composite
def build_drawn_batch(draw: st.DrawFn, session_id: str) -> FactBatch:
    session = msgspec.structs.replace(
        build_session(session_id),
        branch=draw(st.sampled_from((None, 'main', 'work'))),
        started_at=draw(moments),
        cost_usd=draw(st.none() | st.floats(min_value=0, max_value=100, allow_nan=False)),
        lines_added=draw(amounts),
        lines_removed=draw(amounts),
    )
    turn = msgspec.structs.replace(build_turn(session_id), turn_id='turn')
    response = build_response(session_id)
    call = build_call(session_id)
    agent = msgspec.structs.replace(build_agent(session_id), agent_id='agent')
    return FactBatch(
        source=build_source(session_id),
        sessions=(session,),
        turns=draw(build_variants(turn, turn_changes, 'turn_id')),
        responses=draw(build_variants(response, response_changes, 'response_id')),
        calls=draw(build_variants(call, call_changes, 'call_id')),
        agents=draw(build_variants(agent, agent_changes, 'agent_id')),
        hooks=draw(build_variants(build_hook(session_id), hook_changes)),
        events=draw(build_variants(build_event(session_id), event_changes)),
    )


batch_lists = (
    st
    .tuples(*map(st.none().__or__, map(build_drawn_batch, SESSION_IDS)))
    .map(partial(filter, None))
    .map(tuple)
)


def split_turn(turn: TurnRecord) -> dict[str, tuple[int, int]]:
    return {'interruption_rate': (turn.was_interrupted, 1)}


def split_response(response: ResponseRecord) -> dict[str, tuple[int, int]]:
    read = response.cache_read_tokens
    every_input = response.input_tokens + read + response.cache_write_tokens
    return {'cache_hit_ratio': (read, every_input)}


def split_call(call: CallRecord) -> dict[str, tuple[int, int]]:
    return {
        'error_rate': (call.status == 'error', 1),
        'denial_rate': (call.status == 'denied', 1),
        'nested_call_share': (call.is_nested, 1),
        'call_duration_ms': (call.duration_ms or 0, call.duration_ms is not None),
    }


def split_agent(agent: AgentRecord) -> dict[str, tuple[int, int]]:
    return {'agent_unfinished_rate': (not agent.is_finished, 1)}


def split_hook(hook: HookRecord) -> dict[str, tuple[int, int]]:
    return {'hook_failure_rate': (hook.outcome in ('blocked', 'failed'), 1)}


@dataclass(frozen=True, slots=True, kw_only=True)
class RateOracle:
    split: Callable[[Any], dict[str, tuple[int, int]]]
    dimensions: tuple[Dimension, ...]


ORACLES = {
    'turns': RateOracle(split=split_turn, dimensions=('session', 'trigger', 'command')),
    'responses': RateOracle(split=split_response, dimensions=('session', 'model', 'effort')),
    'calls': RateOracle(
        split=split_call,
        dimensions=('session', 'tool', 'program', 'skill', 'plugin', 'mcp_server', 'error_kind'),
    ),
    'agents': RateOracle(split=split_agent, dimensions=('session', 'agent_type', 'model')),
    'hooks': RateOracle(split=split_hook, dimensions=('session', 'hook')),
}
ATTRIBUTES = {'session': 'session_id', 'hook': 'name'}


def divide(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def assert_adds_up(values: list[float | None], total: float | None) -> None:
    known = sum(value for value in values if value is not None)
    if total is None:
        assert None in values
        assert not known
        return

    assert known == pytest.approx(total)


def compute_rates(
    metric: Metric, batches: Iterable[FactBatch], by: list[Dimension]
) -> dict[tuple[object, ...], float | None]:
    numerators: Counter[tuple[object, ...]] = Counter()
    denominators: Counter[tuple[object, ...]] = Counter() if by else Counter({(): 0})
    for record in chain.from_iterable(map(attrgetter(metric.table), batches)):
        key = tuple(getattr(record, ATTRIBUTES.get(name, name)) for name in by)
        numerator, denominator = ORACLES[metric.table].split(record)[metric.name]
        numerators[key] += numerator
        denominators[key] += denominator

    return {key: divide(numerators[key], denominator) for key, denominator in denominators.items()}


class TestAggregateAdditivity:
    @given(batches=batch_lists, data=st.data())
    def test_the_groups_of_an_amount_add_up_to_its_total(
        self, batches: tuple[FactBatch, ...], data: st.DataObject
    ) -> None:
        by = data.draw(
            st.lists(st.sampled_from(EVERY_DIMENSION), min_size=1, max_size=2, unique=True)
        )
        supported = tuple(
            metric.name for metric in AMOUNT_METRICS if metric.dimensions.issuperset(by)
        )
        assume(supported)
        names = tuple(data.draw(st.lists(st.sampled_from(supported), min_size=1, unique=True)))
        tables = create_tables(batches)

        request = AggregateRequest(metrics=names, by=tuple(by), limit=10_000)
        groups = AGGREGATOR.aggregate(tables, request)
        [totals] = AGGREGATOR.aggregate(tables, AggregateRequest(metrics=names)).to_dicts()

        for name in names:
            assert_adds_up(groups[name].to_list(), totals[name])
        assert not groups.select(by).is_duplicated().any()

    @given(batches=batch_lists, metric=st.sampled_from(RATE_METRICS), data=st.data())
    def test_a_rate_is_the_numerators_over_the_denominators_of_its_group(
        self, batches: tuple[FactBatch, ...], metric: Metric, data: st.DataObject
    ) -> None:
        dimensions = st.sampled_from(ORACLES[metric.table].dimensions)
        by = data.draw(st.lists(dimensions, max_size=2, unique=True))
        request = AggregateRequest(metrics=(metric.name,), by=tuple(by), limit=10_000)

        rows = AGGREGATOR.aggregate(create_tables(batches), request)

        rates = {row[:-1]: row[-1] for row in rows.rows()}
        assert rates == pytest.approx(compute_rates(metric, batches, by))


class TestPerSessionTotals:
    @given(
        batches=batch_lists,
        names=st.lists(st.sampled_from(EVERY_NAME), min_size=1, max_size=6, unique=True),
    )
    def test_the_sums_of_the_sessions_give_the_overall_value(
        self, batches: tuple[FactBatch, ...], names: list[str]
    ) -> None:
        tables = create_tables(batches)

        sessions = AGGREGATOR.per_session(tables, names)
        [totals] = AGGREGATOR.aggregate(tables, AggregateRequest(metrics=tuple(names))).to_dicts()

        assert Counter(sessions['session']) == Counter(tables.sessions['session_id'])
        for metric in AGGREGATOR.find_metrics(names):
            self.assert_sessions_give(metric, sessions, totals[metric.name])

    def assert_sessions_give(
        self, metric: Metric, sessions: pl.DataFrame, total: float | None
    ) -> None:
        values = sessions[metric.name].to_list()
        numerators = sessions[f'{metric.name}.numerator'].to_list()
        denominators = sessions[f'{metric.name}.denominator'].to_list()
        if metric.denominator is None:
            assert values == pytest.approx(numerators)
            assert set(denominators) <= {None}
            assert_adds_up(numerators, total)
            return

        assert values == pytest.approx(list(map(divide, numerators, denominators, strict=True)))
        known = sum(numerator for numerator in numerators if numerator is not None)
        assert total == pytest.approx(divide(known, sum(denominators)))
