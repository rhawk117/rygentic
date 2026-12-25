"""Reasons a usage command could not run."""

from typing import TYPE_CHECKING

from rygentic_core.errors import CannotCheckError

from rygentic_usagetool.scope import RepositoryScope, SessionScope

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_usagetool.aggregate.metrics import Dimension
    from rygentic_usagetool.scope import Scope


def describe_scope(scope: Scope) -> str:
    if isinstance(scope, SessionScope):
        return f'session {scope.session_id}'

    span = f'from {scope.period.start.isoformat()} to {scope.period.end.isoformat()}'
    if isinstance(scope, RepositoryScope):
        return f'repository {scope.root} {span}'

    return f'all repositories {span}'


class UnknownMetricError(CannotCheckError):
    def __init__(self, *, name: str, known: tuple[str, ...]) -> None:
        self.name = name
        self.known = known
        super().__init__(f'unknown metric {name!r}: the known metrics are {", ".join(known)}')


class IncompatibleDimensionError(CannotCheckError):
    def __init__(self, *, metric: str, dimension: Dimension) -> None:
        self.metric = metric
        self.dimension = dimension
        super().__init__(
            f'metric {metric} has no dimension {dimension}: drop the dimension or the metric, '
            'and see aggregate --list for the dimensions of each metric'
        )


class ArchiveMissingError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(
            f'no session archive at {path}: pass --config-dir with the Claude Code '
            'configuration folder'
        )


class SessionNotFoundError(CannotCheckError):
    def __init__(self, *, session_id: str) -> None:
        self.session_id = session_id
        super().__init__(
            f'no live transcript for session {session_id}: check the id; if the transcript '
            'was deleted, only the saved facts remain'
        )


class EntryNotFoundError(CannotCheckError):
    def __init__(self, *, session_id: str, entry_uuid: str) -> None:
        self.session_id = session_id
        self.entry_uuid = entry_uuid
        super().__init__(f'the transcript of session {session_id} has no entry {entry_uuid}')


class NoSessionsError(CannotCheckError):
    def __init__(self, *, scope: Scope) -> None:
        self.scope = scope
        super().__init__(
            f'the store has no session for {describe_scope(scope)}: run collect with the '
            'same scope first'
        )


class InvalidQueryError(CannotCheckError):
    def __init__(self, *, reason: str) -> None:
        self.reason = reason
        super().__init__(f'polars rejected the query: {reason}')


class StoreBusyError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(
            f'another process holds the lock of the store at {path}: run the command again '
            'when it has finished'
        )


class StoreUnavailableError(CannotCheckError):
    def __init__(self, *, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f'could not use the store at {path}: {reason}')


class StoreVersionError(CannotCheckError):
    def __init__(self, *, path: Path, found: int, expected: int) -> None:
        self.path = path
        self.found = found
        self.expected = expected
        super().__init__(
            f'the store at {path} has table layout {found} and this version reads layout '
            f'{expected}: its data was left as it is, so pass another --store'
        )
