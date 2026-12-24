"""Collects the responses, hook runs and events that the rows of a transcript report."""

import re
from copy import replace
from dataclasses import dataclass, field
from itertools import chain
from typing import TYPE_CHECKING

from rygentic_usagetool.ingest.programs import keep_name
from rygentic_usagetool.ingest.records import EventRecord, HookRecord, ResponseRecord
from rygentic_usagetool.ingest.rows import (
    AssistantRow,
    AttachmentRow,
    PullRequestRow,
    SystemRow,
    Usage,
    UserRow,
)
from rygentic_usagetool.ingest.turns import is_interruption

if TYPE_CHECKING:
    from datetime import datetime
    from typing import Literal

    from rygentic_usagetool.ingest.rows import AssistantMessage, Attachment, Row

type HookOutcome = Literal['success', 'blocked', 'failed', 'cancelled']
type EventKind = Literal['interruption', 'api_error', 'compaction', 'push', 'pull_request']
type HookKey = tuple[str | None, str]

SYNTHETIC_MODEL = '<synthetic>'
ERROR_CODE = re.compile(r'[a-z_]{1,64}')
HOOK_OUTCOMES: frozendict[str, HookOutcome] = frozendict({
    'hook_success': 'success',
    'hook_blocking_error': 'blocked',
    'hook_non_blocking_error': 'failed',
    'hook_cancelled': 'cancelled',
})
RETURNED_CONTEXT_TYPES = frozenset({'hook_additional_context', 'hook_system_message'})


def find_response_message(row: AssistantRow) -> AssistantMessage | None:
    if bool(row.is_virtual) or bool(row.is_api_error_message):
        return None

    message = row.message
    if message is None or message.model == SYNTHETIC_MODEL:
        return None

    is_named = bool(message.id) and bool(message.model)
    return message if is_named else None


def find_error_code(error: object) -> str | None:
    if not isinstance(error, str) or not ERROR_CODE.fullmatch(error):
        return None

    return error


@dataclass(slots=True, kw_only=True)
class ResponseLog:
    session_id: str
    agent_id: str | None = None
    turn_id: str | None = None
    responses: dict[str, ResponseRecord] = field(default_factory=dict)

    def add_response(self, row: AssistantRow) -> None:
        message = find_response_message(row)
        if message is None:
            return

        response_id = keep_name(message.id)
        if response_id is None:
            return

        usage = message.usage or Usage()
        response = ResponseRecord(
            response_id=response_id,
            session_id=self.session_id,
            turn_id=self.turn_id,
            agent_id=self.agent_id,
            at=row.timestamp,
            model=keep_name(message.model) or 'unknown',
            effort=keep_name(row.effort),
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            cache_read_tokens=usage.cache_read_input_tokens or 0,
            cache_write_tokens=usage.cache_creation_input_tokens or 0,
        )
        if first := self.responses.get(response_id):
            response = replace(response, at=first.at, turn_id=first.turn_id)

        self.responses[response_id] = response

    def add_row(self, row: Row) -> None:
        if isinstance(row, UserRow):
            self.turn_id = keep_name(row.prompt_id) or self.turn_id

        if isinstance(row, AssistantRow):
            self.add_response(row)

    def list_responses(self) -> list[ResponseRecord]:
        return list(self.responses.values())


@dataclass(slots=True, kw_only=True)
class HookLog:
    session_id: str
    agent_id: str | None = None
    outcomes: list[HookRecord] = field(default_factory=list)
    outcome_keys: set[HookKey] = field(default_factory=set)
    returned: dict[HookKey, HookRecord] = field(default_factory=dict)

    def create_hook(self, attachment: Attachment, event: str, at: datetime) -> HookRecord:
        duration_ms = attachment.duration_ms
        return HookRecord(
            session_id=self.session_id,
            agent_id=self.agent_id,
            at=at,
            event=keep_name(event) or 'unknown',
            name=keep_name(attachment.hook_name or event) or 'unknown',
            outcome=HOOK_OUTCOMES.get(attachment.type or '', 'success'),
            duration_ms=None if duration_ms is None else round(duration_ms),
        )

    def add_row(self, row: Row) -> None:
        if not isinstance(row, AttachmentRow) or row.timestamp is None:
            return

        attachment = row.attachment
        if attachment is None or attachment.hook_event is None:
            return

        hook = self.create_hook(attachment, attachment.hook_event, row.timestamp)
        key = (attachment.tool_use_id or row.uuid, hook.name)
        if attachment.type in HOOK_OUTCOMES:
            self.outcomes.append(hook)
            self.outcome_keys.add(key)

        if attachment.type in RETURNED_CONTEXT_TYPES:
            self.returned.setdefault(key, replace(hook, duration_ms=None))

    def list_hooks(self) -> list[HookRecord]:
        unreported = (hook for key, hook in self.returned.items() if key not in self.outcome_keys)
        return list(chain(self.outcomes, unreported))


@dataclass(slots=True, kw_only=True)
class EventLog:
    session_id: str
    agent_id: str | None = None
    events: list[EventRecord] = field(default_factory=list)
    pull_requests: set[str] = field(default_factory=set)

    def create_event(self, kind: EventKind, at: datetime, entry_uuid: str | None) -> EventRecord:
        return EventRecord(
            session_id=self.session_id,
            agent_id=self.agent_id,
            entry_uuid=keep_name(entry_uuid),
            at=at,
            kind=kind,
            detail=None,
            tokens_before=None,
            tokens_after=None,
        )

    def add_pull_request(self, key: str, at: datetime, entry_uuid: str | None) -> None:
        if key in self.pull_requests:
            return

        event = self.create_event('pull_request', at, entry_uuid)
        self.events.append(replace(event, detail=key))
        self.pull_requests.add(key)

    def add_git_operation(self, row: UserRow) -> None:
        operation = row.git_operation
        if operation is None:
            return

        if operation.push:
            event = self.create_event('push', row.timestamp, row.uuid)
            self.events.append(replace(event, detail=keep_name(operation.push.branch)))

        pull_request = operation.pr
        if pull_request is None:
            return

        if bool(key := keep_name(pull_request.url) or keep_name(str(pull_request.number or ''))):
            self.add_pull_request(key, row.timestamp, row.uuid)

    def add_user_row(self, row: UserRow) -> None:
        if is_interruption(row):
            self.events.append(self.create_event('interruption', row.timestamp, row.uuid))

        self.add_git_operation(row)

    def add_compaction(self, row: SystemRow) -> None:
        if row.subtype != 'compact_boundary' or row.timestamp is None:
            return

        event = self.create_event('compaction', row.timestamp, row.uuid)
        metadata = row.compact_metadata
        if metadata:
            event = replace(
                event,
                detail=keep_name(metadata.trigger),
                tokens_before=metadata.pre_tokens,
                tokens_after=metadata.post_tokens,
            )

        self.events.append(event)

    def add_api_error(self, row: AssistantRow) -> None:
        if not bool(row.is_api_error_message):
            return

        event = self.create_event('api_error', row.timestamp, row.uuid)
        self.events.append(replace(event, detail=find_error_code(row.error)))

    def add_pull_request_row(self, row: PullRequestRow) -> None:
        key = keep_name(row.pr_url) or keep_name(str(row.pr_number or ''))
        if bool(key) and row.timestamp:
            self.add_pull_request(key, row.timestamp, None)

    def add_row(self, row: Row) -> None:
        if isinstance(row, UserRow):
            self.add_user_row(row)

        if isinstance(row, AssistantRow):
            self.add_api_error(row)

        if isinstance(row, SystemRow):
            self.add_compaction(row)

        if isinstance(row, PullRequestRow):
            self.add_pull_request_row(row)

    def list_events(self) -> list[EventRecord]:
        return self.events
