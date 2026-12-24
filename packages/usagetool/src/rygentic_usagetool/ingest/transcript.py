"""Turns the rows of one transcript, a session's or a subagent's, into a batch of facts."""

from copy import replace
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import TYPE_CHECKING

import msgspec

from rygentic_usagetool.ingest.activity import EventLog, HookLog, ResponseLog
from rygentic_usagetool.ingest.calls import CallPairing
from rygentic_usagetool.ingest.programs import keep_name, keep_path, keep_title
from rygentic_usagetool.ingest.records import (
    AgentRecord,
    FactBatch,
    SessionRecord,
    SourceRecord,
)
from rygentic_usagetool.ingest.rows import (
    AssistantRow,
    AttachmentRow,
    CostStateRow,
    PullRequestRow,
    RowReader,
    SystemRow,
    TitleRow,
    UserRow,
    WorktreeStateRow,
)
from rygentic_usagetool.ingest.turns import TurnLog

if TYPE_CHECKING:
    from collections.abc import Iterable
    from datetime import datetime

    from rygentic_usagetool.ingest.records import SourceKind
    from rygentic_usagetool.ingest.rows import Row
    from rygentic_usagetool.locate import RepositoryLocator

type TempFolders = tuple[PurePath, ...]


class AgentMeta(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    agent_type: str = 'unknown'
    model: str | None = None
    spawn_depth: int = 1
    parent_agent_id: str | None = None
    finished: bool = False
    stopped_by_user: bool = False


@dataclass(slots=True, kw_only=True, frozen=True)
class TranscriptOrigin:
    source_id: str
    session_id: str
    fingerprint: str
    parser_version: int
    read_at: datetime


@dataclass(slots=True, kw_only=True, frozen=True)
class Subagent:
    agent_id: str
    meta: AgentMeta


def is_temporary(cwd: str, temp_folders: TempFolders) -> bool:
    path = PurePath(cwd)
    return any(path.is_relative_to(folder) for folder in temp_folders)


@dataclass(slots=True, kw_only=True)
class SessionOverview:
    cwd: str | None = None
    original_cwd: str | None = None
    branch: str | None = None
    version: str | None = None
    entrypoint: str | None = None
    custom_title: str | None = None
    ai_title: str | None = None
    cost: CostStateRow | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None

    @property
    def folder(self) -> str | None:
        return self.cwd or self.original_cwd

    def add_time(self, at: datetime | None) -> None:
        if at is None:
            return

        self.started_at = min(self.started_at or at, at)
        self.ended_at = max(self.ended_at or at, at)

    def add_entry(self, row: UserRow | AssistantRow) -> None:
        self.cwd = self.cwd or keep_path(row.cwd)
        self.branch = keep_name(row.git_branch) or self.branch
        self.version = keep_name(row.version) or self.version
        self.entrypoint = self.entrypoint or keep_name(row.entrypoint)

    def add_title(self, row: TitleRow) -> None:
        self.custom_title = keep_title(row.custom_title) or self.custom_title
        self.ai_title = keep_title(row.ai_title) or self.ai_title

    def add_row(self, row: Row) -> None:
        if isinstance(row, UserRow | AssistantRow):
            self.add_entry(row)

        if isinstance(row, UserRow | AssistantRow | SystemRow | AttachmentRow | PullRequestRow):
            self.add_time(row.timestamp)

        if isinstance(row, TitleRow):
            self.add_title(row)

        if isinstance(row, CostStateRow):
            self.cost = row

        if isinstance(row, WorktreeStateRow) and row.worktree_session:
            original_cwd = keep_path(row.worktree_session.original_cwd)
            self.original_cwd = original_cwd or self.original_cwd


@dataclass(slots=True, kw_only=True)
class TranscriptFold:
    locator: RepositoryLocator
    pairing: CallPairing
    response_log: ResponseLog
    hook_log: HookLog
    event_log: EventLog
    overview: SessionOverview = field(default_factory=SessionOverview)
    is_located: bool = False

    def locate_calls(self) -> None:
        folder = self.overview.folder
        if self.is_located or folder is None:
            return

        repository = PurePath(self.locator.locate(folder))
        self.pairing = replace(self.pairing, repository=repository)
        self.is_located = True

    def add_row(self, row: Row) -> None:
        self.overview.add_row(row)
        self.locate_calls()
        self.pairing.add_row(row)
        self.response_log.add_row(row)
        self.hook_log.add_row(row)
        self.event_log.add_row(row)

    def create_batch(self, source: SourceRecord) -> FactBatch:
        agent_id = self.response_log.agent_id
        calls = self.pairing.list_calls()
        if agent_id is not None:
            calls = [replace(call, agent_id=agent_id) for call in calls]

        return FactBatch(
            source=source,
            responses=tuple(self.response_log.list_responses()),
            calls=tuple(calls),
            hooks=tuple(self.hook_log.list_hooks()),
            events=tuple(self.event_log.list_events()),
        )


def create_fold(
    locator: RepositoryLocator, session_id: str, agent_id: str | None
) -> TranscriptFold:
    return TranscriptFold(
        locator=locator,
        pairing=CallPairing(session_id=session_id, repository=PurePath()),
        response_log=ResponseLog(session_id=session_id, agent_id=agent_id),
        hook_log=HookLog(session_id=session_id, agent_id=agent_id),
        event_log=EventLog(session_id=session_id, agent_id=agent_id),
    )


def create_source(origin: TranscriptOrigin, kind: SourceKind, reader: RowReader) -> SourceRecord:
    return SourceRecord(
        source_id=origin.source_id,
        kind=kind,
        session_id=origin.session_id,
        fingerprint=origin.fingerprint,
        parser_version=origin.parser_version,
        read_at=origin.read_at,
        rows=reader.rows,
        skipped_rows=reader.skipped_rows,
        unknown_types=reader.unknown_types.total(),
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class TranscriptReader:
    locator: RepositoryLocator
    temp_folders: TempFolders

    def create_sessions(
        self, session_id: str, overview: SessionOverview
    ) -> tuple[SessionRecord, ...]:
        if overview.started_at is None or overview.ended_at is None:
            return ()

        folder = overview.folder
        cost = overview.cost or CostStateRow()
        session = SessionRecord(
            session_id=session_id,
            repository='' if folder is None else self.locator.locate(folder),
            branch=overview.branch,
            title=overview.custom_title or overview.ai_title,
            entrypoint=overview.entrypoint,
            version=overview.version,
            is_temporary=folder is not None and is_temporary(folder, self.temp_folders),
            has_transcript=True,
            started_at=overview.started_at,
            ended_at=overview.ended_at,
            cost_usd=cost.total_cost_usd,
            lines_added=cost.total_lines_added,
            lines_removed=cost.total_lines_removed,
        )
        return (session,)

    def read_session(self, lines: Iterable[bytes], origin: TranscriptOrigin) -> FactBatch:
        reader = RowReader()
        fold = create_fold(self.locator, origin.session_id, None)
        turn_log = TurnLog(session_id=origin.session_id)
        for row in reader.read_rows(lines):
            fold.add_row(row)
            turn_log.add_row(row)

        batch = fold.create_batch(create_source(origin, 'transcript', reader))
        return replace(
            batch,
            sessions=self.create_sessions(origin.session_id, fold.overview),
            turns=tuple(turn_log.list_turns()),
            unknown_types=dict(reader.unknown_types),
        )

    def read_subagent(
        self, lines: Iterable[bytes], origin: TranscriptOrigin, subagent: Subagent
    ) -> FactBatch:
        reader = RowReader()
        fold = create_fold(self.locator, origin.session_id, subagent.agent_id)
        for row in reader.read_rows(lines):
            fold.add_row(row)

        batch = fold.create_batch(create_source(origin, 'subagent', reader))
        return replace(
            batch,
            agents=create_agents(origin.session_id, subagent, fold.overview),
            unknown_types=dict(reader.unknown_types),
        )


def create_agents(
    session_id: str, subagent: Subagent, overview: SessionOverview
) -> tuple[AgentRecord, ...]:
    if overview.started_at is None or overview.ended_at is None:
        return ()

    meta = subagent.meta
    agent = AgentRecord(
        agent_id=subagent.agent_id,
        session_id=session_id,
        parent_agent_id=keep_name(meta.parent_agent_id),
        agent_type=keep_name(meta.agent_type) or 'unknown',
        model=keep_name(meta.model),
        depth=meta.spawn_depth,
        started_at=overview.started_at,
        ended_at=overview.ended_at,
        is_finished=meta.finished,
        was_stopped_by_user=meta.stopped_by_user,
    )
    return (agent,)
