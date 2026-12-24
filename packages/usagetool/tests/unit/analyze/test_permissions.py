from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.analyze.permissions import PermissionFriction
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.unit.analyze.inputs import (
    create_call,
    create_empty_input,
    create_input,
    create_session_batch,
)

if TYPE_CHECKING:
    from rygentic_usagetool.store import UsageTables


@pytest.fixture
def denied_tables() -> UsageTables:
    calls = (
        create_call('s1', 0, status='denied', denial='user-rejected'),
        create_call('s1', 1),
        create_call('s1', 2, status='interrupted', denial='interrupted'),
        create_call('s1', 3, status='error'),
    )
    return create_tables((create_session_batch('s1', calls=calls),))


class TestPermissionFriction:
    def test_denials_are_a_share_of_the_calls_of_the_tool(self, denied_tables: UsageTables) -> None:
        [insight] = PermissionFriction().analyze(create_input(denied_tables))

        assert insight.subject == 'Bash git (user-rejected)'
        assert insight.measures == {'denials': 1.0, 'denial_rate': 0.25}
        assert [example.entry_uuid for example in insight.examples] == ['s1-0']

    def test_empty_tables_give_no_insight(self) -> None:
        assert PermissionFriction().analyze(create_empty_input()) == []
