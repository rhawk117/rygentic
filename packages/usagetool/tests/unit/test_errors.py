from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.errors import (
    ArchiveMissingError,
    EntryNotFoundError,
    IncompatibleDimensionError,
    InvalidQueryError,
    NoSessionsError,
    SessionNotFoundError,
    StoreBusyError,
    StoreUnavailableError,
    StoreVersionError,
    UnknownMetricError,
)
from rygentic_usagetool.scope import EverythingScope, Period, RepositoryScope, SessionScope

if TYPE_CHECKING:
    from rygentic_core.errors import CannotCheckError

STORE = Path('/data/store')
MARCH = Period(start=datetime(2026, 3, 1, tzinfo=UTC), end=datetime(2026, 4, 1, tzinfo=UTC))


def error_message_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        ('error', 'named'),
        [
            pytest.param(
                UnknownMetricError(name='costs', known=('cost_usd', 'turns')),
                ('costs', 'cost_usd', 'turns'),
                id='unknown-metric',
            ),
            pytest.param(
                IncompatibleDimensionError(metric='cost_usd', dimension='tool'),
                ('cost_usd', 'tool'),
                id='incompatible-dimension',
            ),
            pytest.param(ArchiveMissingError(path=STORE), (str(STORE),), id='archive'),
            pytest.param(SessionNotFoundError(session_id='s-9'), ('s-9',), id='session'),
            pytest.param(
                EntryNotFoundError(session_id='s-9', entry_uuid='e-4'), ('s-9', 'e-4'), id='entry'
            ),
            pytest.param(
                NoSessionsError(scope=SessionScope(session_id='s-9')),
                ('s-9', 'collect'),
                id='no-session',
            ),
            pytest.param(
                NoSessionsError(scope=RepositoryScope(root=Path('/work/app'), period=MARCH)),
                (str(Path('/work/app')), '2026-03-01', 'collect'),
                id='no-session-in-repository',
            ),
            pytest.param(
                NoSessionsError(scope=EverythingScope(period=MARCH)),
                ('2026-03-01', '2026-04-01', 'collect'),
                id='no-session-anywhere',
            ),
            pytest.param(InvalidQueryError(reason='no table x'), ('no table x',), id='query'),
            pytest.param(StoreBusyError(path=STORE), (str(STORE),), id='busy'),
            pytest.param(
                StoreUnavailableError(path=STORE, reason='read-only'),
                (str(STORE), 'read-only'),
                id='unavailable',
            ),
            pytest.param(
                StoreVersionError(path=STORE, found=7, expected=9),
                (str(STORE), '7', '9', 'left as it is'),
                id='version',
            ),
        ],
    )


class TestMessages:
    @error_message_cases()
    def test_the_message_names_the_wrong_value_and_the_way_out(
        self, error: CannotCheckError, named: tuple[str, ...]
    ) -> None:
        message = str(error)

        assert all(part in message for part in named)
