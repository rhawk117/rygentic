"""The session, the agent and the current turn of one transcript, which its logs share."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_usagetool.ingest.programs import keep_name
from rygentic_usagetool.ingest.rows import UserRow

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.rows import Row


@dataclass(slots=True, kw_only=True)
class TranscriptThread:
    session_id: str
    agent_id: str | None = None
    turn_id: str | None = None

    def add_row(self, row: Row) -> None:
        if isinstance(row, UserRow):
            self.turn_id = keep_name(row.prompt_id) or self.turn_id
