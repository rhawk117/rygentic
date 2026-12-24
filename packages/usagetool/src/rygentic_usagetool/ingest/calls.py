"""Pairs each tool use of a transcript with its result, by id, into call records."""

import re
from copy import replace
from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING

from rygentic_usagetool.ingest.programs import (
    find_file_path,
    find_program,
    find_skill,
    keep_name,
)
from rygentic_usagetool.ingest.records import CallRecord
from rygentic_usagetool.ingest.rows import (
    AssistantRow,
    ToolInput,
    UserRow,
    join_text,
    list_blocks,
)

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime
    from pathlib import PurePath

    from rygentic_usagetool.ingest.rows import Block, Row
    from rygentic_usagetool.scope import CallStatus, ErrorKind

SHELL_TOOLS = frozenset({'Bash', 'Monitor', 'PowerShell'})
MCP_PREFIX = 'mcp__'
EXIT_CODE = re.compile(r'Exit code \d')
ERROR_MARKERS: tuple[tuple[str, ErrorKind], ...] = (
    ('File does not exist', 'file_missing'),
    ('File has not been read yet', 'file_not_read'),
    ('String to replace not found', 'edit_mismatch'),
    ('matches of the string to replace', 'edit_mismatch'),
    ('has been modified since read', 'edit_mismatch'),
    ('Permission denied for', 'permission'),
    ('Permission for this action was denied', 'permission'),
    ('requested permissions', 'permission'),
    ('timed out', 'timeout'),
    ('Error executing tool', 'mcp'),
)


def find_mcp_server(tool: str) -> str | None:
    if not tool.startswith(MCP_PREFIX):
        return None

    server, separator, _ = tool.removeprefix(MCP_PREFIX).partition('__')
    return server if separator else None


def classify_error(tool: str, text: str) -> ErrorKind:
    if tool.startswith(MCP_PREFIX):
        return 'mcp'

    if EXIT_CODE.match(text):
        return 'command_failed'

    return next((kind for marker, kind in ERROR_MARKERS if marker in text), 'other')


def find_status(denial: str | None, *, is_error: bool) -> CallStatus:
    if denial == 'interrupted':
        return 'interrupted'

    if denial is not None:
        return 'denied'

    return 'error' if is_error else 'ok'


def keep_denial(denial: str | None) -> str | None:
    if denial is None:
        return None

    return keep_name(denial) or 'unknown'


def measure_duration(started_at: datetime, ended_at: datetime) -> int | None:
    duration_ms = (ended_at - started_at) // timedelta(milliseconds=1)
    return duration_ms if duration_ms >= 0 else None


def finish_call(call: CallRecord, row: UserRow, block: Block) -> CallRecord:
    text = join_text(block.content)
    denial = keep_denial(row.tool_denial_kind)
    status = find_status(denial, is_error=bool(block.is_error))
    error_kind = classify_error(call.tool, text) if status == 'error' else None
    return replace(
        call,
        duration_ms=measure_duration(call.at, row.timestamp),
        result_bytes=len(text.encode()),
        status=status,
        denial=denial,
        error_kind=error_kind,
    )


@dataclass(slots=True, kw_only=True)
class CallPairing:
    session_id: str
    repository: PurePath
    turn_id: str | None = None
    calls: dict[str, CallRecord] = field(default_factory=dict)

    def start_call(self, row: AssistantRow, block: Block) -> None:
        call_id = keep_name(block.id)
        if block.type != 'tool_use' or call_id is None or block.name is None:
            return

        tool = keep_name(block.name) or 'unknown'
        tool_input = block.input or ToolInput()
        command = tool_input.command if block.name in SHELL_TOOLS else None
        invoked_skill = find_skill(tool_input.skill) if block.name == 'Skill' else None
        call = CallRecord(
            call_id=call_id,
            session_id=self.session_id,
            turn_id=self.turn_id,
            agent_id=keep_name(row.agent_id),
            entry_uuid=keep_name(row.uuid) or 'unknown',
            at=row.timestamp,
            duration_ms=None,
            result_bytes=0,
            tool=tool,
            program=find_program(command),
            file_path=find_file_path(tool_input.file_path, self.repository),
            skill=invoked_skill or find_skill(row.attribution_skill),
            plugin=keep_name(row.attribution_plugin),
            mcp_server=find_mcp_server(tool),
            is_nested=bool(row.is_virtual),
            status='unfinished',
            denial=None,
            error_kind=None,
        )
        self.calls.setdefault(call.call_id, call)

    def end_call(self, row: UserRow, block: Block) -> None:
        if block.type != 'tool_result' or block.tool_use_id is None:
            return

        call = self.calls.get(block.tool_use_id)
        if call and call.status == 'unfinished':
            self.calls[call.call_id] = finish_call(call, row, block)

    def add_row(self, row: Row) -> None:
        if isinstance(row, AssistantRow) and row.message:
            for block in list_blocks(row.message.content):
                self.start_call(row, block)

        if isinstance(row, UserRow):
            self.turn_id = keep_name(row.prompt_id) or self.turn_id

        if isinstance(row, UserRow) and row.message:
            for block in list_blocks(row.message.content):
                self.end_call(row, block)

    def list_calls(self) -> list[CallRecord]:
        return list(self.calls.values())


def pair_calls(rows: Iterable[Row], *, session_id: str, repository: PurePath) -> list[CallRecord]:
    pairing = CallPairing(session_id=session_id, repository=repository)
    for row in rows:
        pairing.add_row(row)

    return pairing.list_calls()
