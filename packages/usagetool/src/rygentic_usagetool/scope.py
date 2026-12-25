"""What a command looks at: the sessions in scope, and the closed sets its facts use."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from datetime import datetime
    from pathlib import Path


@dataclass(slots=True, kw_only=True, frozen=True)
class Period:
    start: datetime
    end: datetime

    @property
    def previous(self) -> Period:
        length = self.end - self.start
        return Period(start=self.start - length, end=self.start)


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionScope:
    session_id: str


@dataclass(slots=True, kw_only=True, frozen=True)
class RepositoryScope:
    root: Path
    period: Period


@dataclass(slots=True, kw_only=True, frozen=True)
class EverythingScope:
    period: Period
    include_temporary: bool = False


type Scope = SessionScope | RepositoryScope | EverythingScope

type CallStatus = Literal['ok', 'error', 'denied', 'interrupted', 'unfinished']
type ErrorKind = Literal[
    'command_failed',
    'file_missing',
    'file_not_read',
    'edit_mismatch',
    'permission',
    'timeout',
    'mcp',
    'other',
]
