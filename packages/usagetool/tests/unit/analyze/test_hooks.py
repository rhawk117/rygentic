from datetime import timedelta
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.analyze.hooks import HookBlocks, HookOverhead
from rygentic_usagetool.analyze.model import EntryReference
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import STARTED_AT, build_hook
from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from rygentic_usagetool.store import UsageTables


@pytest.fixture
def hooked_tables() -> UsageTables:
    hook = build_hook('s1')
    hooks = (
        msgspec.structs.replace(hook, name='guard', duration_ms=1500, outcome='blocked'),
        msgspec.structs.replace(hook, name='guard', duration_ms=None, outcome='failed'),
        msgspec.structs.replace(hook, name='untimed', duration_ms=None),
    )
    return create_tables((create_session_batch('s1', hooks=hooks),))


@pytest.fixture
def blocked_tables() -> UsageTables:
    calls = (
        create_call('s1', 0, tool='Edit'),
        create_call('s1', 1, tool='Edit', at=STARTED_AT + timedelta(seconds=10)),
        create_call('s1', 2, tool='Read', at=STARTED_AT + timedelta(seconds=11)),
        create_call('s1', 3, tool='Edit', at=STARTED_AT + timedelta(seconds=20)),
    )
    hook = msgspec.structs.replace(build_hook('s1'), at=STARTED_AT + timedelta(seconds=12))
    hooks = (
        msgspec.structs.replace(hook, name='PostToolUse:Edit', outcome='blocked'),
        msgspec.structs.replace(hook, name='PostToolUse:Edit', outcome='blocked'),
        msgspec.structs.replace(hook, name='PostToolUse:Edit'),
        msgspec.structs.replace(hook, name='PostToolUse:Edit'),
        msgspec.structs.replace(hook, name='PostToolUse:Read'),
        msgspec.structs.replace(hook, name='Stop', outcome='blocked'),
        msgspec.structs.replace(hook, name='Stop', outcome='blocked'),
        msgspec.structs.replace(hook, name='Stop', outcome='blocked'),
    )
    return create_tables((create_session_batch('s1', calls=calls, hooks=hooks),))


class TestHookBlocks:
    def test_only_hooks_that_block_are_ranked_by_their_blocks(
        self, blocked_tables: UsageTables
    ) -> None:
        stop, edit = HookBlocks().analyze(create_input(blocked_tables))

        assert (stop.subject, stop.measures) == ('Stop', {'blocks': 3.0, 'blocked_share': 1.0})
        assert (edit.subject, edit.measures) == (
            'PostToolUse:Edit',
            {'blocks': 2.0, 'blocked_share': 0.5},
        )

    def test_the_example_is_the_last_call_of_that_tool_before_the_block(
        self, blocked_tables: UsageTables
    ) -> None:
        stop, edit = HookBlocks().analyze(create_input(blocked_tables))

        assert edit.examples == [EntryReference(session_id='s1', entry_uuid='s1-1')]
        assert stop.examples == []

    def test_empty_tables_give_no_insight(self) -> None:
        assert HookBlocks().analyze(create_empty_input()) == []


class TestHookOverhead:
    def test_hooks_are_ordered_by_the_time_they_took(self, hooked_tables: UsageTables) -> None:
        guard, untimed = HookOverhead().analyze(create_input(hooked_tables))

        assert (guard.subject, guard.sessions, guard.examples) == ('guard', 1, [])
        assert guard.measures == {
            'total_seconds': 1.5,
            'runs': 2.0,
            'timed_share': 0.5,
            'blocked_share': 0.5,
            'failed_share': 0.5,
        }
        assert 'total_seconds' not in untimed.measures

    def test_empty_tables_give_no_insight(self) -> None:
        assert HookOverhead().analyze(create_empty_input()) == []
