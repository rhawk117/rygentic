"""The saved row shapes, one class per table, and the batch one source reads into."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Literal

import msgspec

from rygentic_usagetool.scope import CallStatus, ErrorKind

if TYPE_CHECKING:
    from collections.abc import Mapping

type SourceKind = Literal['transcript', 'subagent', 'prompt_history', 'insights', 'git']
type TurnTrigger = Literal['human', 'slash_command', 'notification', 'peer', 'headless']


class SourceRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    source_id: str
    kind: SourceKind
    session_id: str | None
    fingerprint: str
    parser_version: int
    read_at: datetime
    rows: int
    skipped_rows: int
    unknown_types: int


class SessionRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    session_id: str
    repository: str
    branch: str | None
    title: str | None
    entrypoint: str | None
    version: str | None
    is_temporary: bool
    has_transcript: bool
    started_at: datetime
    ended_at: datetime
    cost_usd: float | None
    lines_added: int | None
    lines_removed: int | None


class TurnRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    session_id: str
    turn_id: str
    position: int
    trigger: TurnTrigger
    command: str | None
    prompt_chars: int
    started_at: datetime
    active_ms: int | None
    was_interrupted: bool


class ResponseRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    response_id: str
    session_id: str
    turn_id: str | None
    agent_id: str | None
    at: datetime
    model: str
    effort: str | None
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int


class CallRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    call_id: str
    session_id: str
    turn_id: str | None
    agent_id: str | None
    entry_uuid: str
    at: datetime
    duration_ms: int | None
    result_bytes: int
    tool: str
    program: str | None
    file_path: str | None
    skill: str | None
    plugin: str | None
    mcp_server: str | None
    is_nested: bool
    status: CallStatus
    denial: str | None
    error_kind: ErrorKind | None


class AgentRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    agent_id: str
    session_id: str
    parent_agent_id: str | None
    agent_type: str
    model: str | None
    depth: int
    started_at: datetime
    ended_at: datetime
    is_finished: bool
    was_stopped_by_user: bool


class HookRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    session_id: str
    agent_id: str | None
    at: datetime
    event: str
    name: str
    outcome: Literal['success', 'blocked', 'failed', 'cancelled']
    duration_ms: int | None


class EventRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    session_id: str
    agent_id: str | None
    entry_uuid: str | None
    at: datetime
    kind: Literal['interruption', 'api_error', 'compaction', 'push', 'pull_request']
    detail: str | None
    tokens_before: int | None
    tokens_after: int | None


class CommitRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    sha: str
    repository: str
    session_id: str | None
    committed_at: datetime
    files: int
    lines_added: int
    lines_removed: int
    is_on_default_branch: bool
    pull_request: int | None


class LabelRecord(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    session_id: str
    group: Literal['outcome', 'friction', 'satisfaction', 'goal', 'helpfulness']
    label: str
    count: int


@dataclass(slots=True, kw_only=True, frozen=True)
class FactBatch:
    source: SourceRecord
    sessions: tuple[SessionRecord, ...] = ()
    turns: tuple[TurnRecord, ...] = ()
    responses: tuple[ResponseRecord, ...] = ()
    calls: tuple[CallRecord, ...] = ()
    agents: tuple[AgentRecord, ...] = ()
    hooks: tuple[HookRecord, ...] = ()
    events: tuple[EventRecord, ...] = ()
    commits: tuple[CommitRecord, ...] = ()
    labels: tuple[LabelRecord, ...] = ()
    unknown_types: Mapping[str, int] = field(default_factory=dict)
