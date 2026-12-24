"""Groups the rows of a main transcript into turns, one per prompt id."""

import re
from copy import replace
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from rygentic_usagetool.ingest.programs import find_skill, keep_name
from rygentic_usagetool.ingest.records import TurnRecord
from rygentic_usagetool.ingest.rows import SystemRow, UserRow, join_text, list_blocks

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import TurnTrigger
    from rygentic_usagetool.ingest.rows import Content, Row

INTERRUPTION_MARKER = '[Request interrupted'
NOT_PROMPT_PREFIXES = (
    INTERRUPTION_MARKER,
    '<local-command-caveat>',
    '<local-command-stdout>',
    '<bash-stdout>',
)
COMMAND_PREFIXES = ('<command-message>', '<command-name>')
COMMAND_NAME = re.compile(r'<command-name>/?(?P<name>[^<]*)</command-name>')
TURN_ORIGINS: frozendict[str, TurnTrigger] = frozendict({
    'human': 'human',
    'peer': 'peer',
    'task_notification': 'notification',
    'system': 'notification',
    'sdk': 'headless',
})
ORIGIN_KINDS: frozendict[str, TurnTrigger] = frozendict({
    'human': 'human',
    'peer': 'peer',
    'coordinator': 'peer',
    'task-notification': 'notification',
})


def find_content(row: UserRow) -> Content:
    return row.message.content if row.message else None


def is_interruption(row: UserRow) -> bool:
    if row.interrupted_message_id is not None:
        return True

    return join_text(find_content(row)).startswith(INTERRUPTION_MARKER)


def is_prompt(row: UserRow) -> bool:
    if bool(row.is_virtual) or bool(row.is_compact_summary):
        return False

    content = find_content(row)
    if any(block.type == 'tool_result' for block in list_blocks(content)):
        return False

    return not join_text(content).startswith(NOT_PROMPT_PREFIXES)


def find_trigger(row: UserRow) -> TurnTrigger:
    if trigger := TURN_ORIGINS.get(row.turn_origin or ''):
        return trigger

    origin_kind = row.origin.kind if row.origin else None
    if trigger := ORIGIN_KINDS.get(origin_kind or ''):
        return trigger

    is_headless = (row.entrypoint or '').startswith('sdk')
    return 'headless' if is_headless else 'human'


def find_command(text: str) -> str | None:
    if not text.lstrip().startswith(COMMAND_PREFIXES):
        return None

    matched = COMMAND_NAME.search(text)
    return find_skill(matched['name']) if matched else None


def apply_prompt(turn: TurnRecord, row: UserRow) -> TurnRecord:
    text = join_text(find_content(row))
    trigger = find_trigger(row)
    command = find_command(text) if trigger == 'human' else None
    return replace(
        turn,
        trigger=trigger if command is None else 'slash_command',
        command=command,
        prompt_chars=len(text),
    )


@dataclass(slots=True, kw_only=True)
class TurnLog:
    session_id: str
    turns: dict[str, TurnRecord] = field(default_factory=dict)
    prompted_ids: set[str] = field(default_factory=set)
    latest_id: str | None = None
    open_id: str | None = None

    def mark_interrupted(self, prompt_id: str | None) -> None:
        turn_id = prompt_id if prompt_id in self.turns else self.latest_id
        if turn_id is not None:
            self.turns[turn_id] = replace(self.turns[turn_id], was_interrupted=True)

    def open_turn(self, row: UserRow, turn_id: str) -> None:
        turn = TurnRecord(
            session_id=self.session_id,
            turn_id=turn_id,
            position=len(self.turns),
            trigger=find_trigger(row),
            command=None,
            prompt_chars=0,
            started_at=row.timestamp,
            active_ms=None,
            was_interrupted=False,
        )
        self.turns.setdefault(turn_id, turn)
        self.latest_id = turn_id
        self.open_id = turn_id

    def add_prompt(self, row: UserRow, turn_id: str) -> None:
        if turn_id in self.prompted_ids or not is_prompt(row):
            return

        self.turns[turn_id] = apply_prompt(self.turns[turn_id], row)
        self.prompted_ids.add(turn_id)

    def add_user_row(self, row: UserRow) -> None:
        prompt_id = keep_name(row.prompt_id)
        if is_interruption(row):
            self.mark_interrupted(prompt_id)

        if prompt_id is None or join_text(find_content(row)).startswith(INTERRUPTION_MARKER):
            return

        self.open_turn(row, prompt_id)
        self.add_prompt(row, prompt_id)

    def close_turn(self, duration_ms: float) -> None:
        if self.open_id is None:
            return

        turn = self.turns[self.open_id]
        active_ms = (turn.active_ms or 0) + round(duration_ms)
        self.turns[self.open_id] = replace(turn, active_ms=active_ms)
        self.open_id = None

    def add_row(self, row: Row) -> None:
        if isinstance(row, UserRow):
            self.add_user_row(row)

        if not isinstance(row, SystemRow) or row.subtype != 'turn_duration':
            return

        if row.duration_ms is not None:
            self.close_turn(row.duration_ms)

    def list_turns(self) -> list[TurnRecord]:
        return list(self.turns.values())
