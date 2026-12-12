"""Decides whether a headless session gave a usable verdict."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.errors import RoutingFailedError

if TYPE_CHECKING:
    from rygentic_skilltool.tune.routing.transcript import SessionTranscript


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionPolicy:
    request: str
    team: frozenset[str]
    transcript: SessionTranscript
    stderr: str = ''

    @property
    def stderr_summary(self) -> str:
        lines = [line.strip() for line in self.stderr.splitlines() if line.strip()]
        return next(reversed(lines), '')

    @property
    def unlisted(self) -> list[str]:
        return sorted(self.team - self.transcript.listed)

    def get_session_problem(self) -> RoutingFailedError | None:
        if not self.transcript.is_finished:
            detail = self.transcript.failure_detail or self.stderr_summary
            return RoutingFailedError(request=self.request, detail=detail)

        if names := ', '.join(self.unlisted):
            detail = f'staged skills were not listed: {names}'
            return RoutingFailedError(request=self.request, detail=detail)

        return None
