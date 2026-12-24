from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.analyze.hooks import HookOverhead
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import build_hook
from packages.usagetool.tests.unit.analyze.inputs import (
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
