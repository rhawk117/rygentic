"""What a case starts from: the sessions in its archive and the files in its workspace."""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING

from transcript import Session
from work import build_task_turns

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from transcript import Turn
    from work import Stack


@dataclass(slots=True, kw_only=True, frozen=True)
class Archive:
    sessions: tuple[Session, ...]
    files: Mapping[str, str] = field(default_factory=frozendict)


@dataclass(slots=True, kw_only=True, frozen=True)
class Workspace:
    folder: str
    now: datetime

    def go_back(self, days: int, *, hour: int = 10) -> datetime:
        day = self.now - timedelta(days=days)
        return day.replace(hour=hour, minute=0, second=0, microsecond=0)


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionPlan:
    folder: str
    stack: Stack

    def build(self, started_at: datetime, planted: tuple[Turn, ...] = ()) -> Session:
        index = started_at.toordinal()
        ordinary = build_task_turns(self.stack, self.folder, index)
        return Session(
            title=f'{ordinary[0].prompt.rstrip(".")} ({started_at:%b %d})',
            folder=self.folder,
            started_at=started_at,
            turns=(*ordinary, *planted),
            cost_usd=round(1.4 + index % 5 * 0.55, 2),
        )
