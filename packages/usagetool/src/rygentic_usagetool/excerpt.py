"""Reads the entries around one entry of a live transcript, with likely secrets masked."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from itertools import chain, islice
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec

from rygentic_usagetool.errors import EntryNotFoundError, SessionNotFoundError
from rygentic_usagetool.ingest.discover import list_subagent_transcripts, list_transcripts
from rygentic_usagetool.ingest.rows import (
    AssistantRow,
    AttachmentRow,
    RowReader,
    SystemRow,
    UserRow,
)
from rygentic_usagetool.ingest.sources import open_transcript
from rygentic_usagetool.ingest.text import read_line_text
from rygentic_usagetool.redact import redact_text

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from rygentic_usagetool.analyze.model import EntryReference
    from rygentic_usagetool.ingest.rows import Row

TEXT_LIMIT = 2000
EXCERPT_CONTEXT = 3
BLOCKING_TYPE = 'hook_blocking_error'
DIALOGUE_ROLES = frozenset({'user', 'assistant', 'hook'})
ROLES: frozendict[type, str] = frozendict({
    UserRow: 'user',
    AssistantRow: 'assistant',
    SystemRow: 'system',
    AttachmentRow: 'attachment',
})


class ExcerptEntry(msgspec.Struct, frozen=True, kw_only=True):
    entry_uuid: str
    at: datetime
    role: str
    text: str
    is_target: bool


class Excerpt(msgspec.Struct, frozen=True, kw_only=True):
    session_id: str
    entries: list[ExcerptEntry]
    masked: int


def cut_text(text: str) -> str:
    if len(text) <= TEXT_LIMIT:
        return text

    half = TEXT_LIMIT // 2
    return f'{text[:half]}\n[cut {len(text) - TEXT_LIMIT} characters]\n{text[-half:]}'


@dataclass(slots=True, kw_only=True, frozen=True)
class TranscriptEntry:
    uuid: str
    at: datetime
    role: str
    line: bytes

    @property
    def is_dialogue(self) -> bool:
        return self.role in DIALOGUE_ROLES

    def read_text(self) -> str:
        if not self.is_dialogue:
            return ''

        return read_line_text(self.line)


def name_role(row: Row) -> str:
    if isinstance(row, AttachmentRow) and row.attachment and row.attachment.type == BLOCKING_TYPE:
        return 'hook'

    return ROLES[type(row)]


def create_entry(row: Row | None, line: bytes) -> TranscriptEntry | None:
    if not isinstance(row, UserRow | AssistantRow | SystemRow | AttachmentRow):
        return None

    if row.uuid is None or row.timestamp is None:
        return None

    return TranscriptEntry(uuid=row.uuid, at=row.timestamp, role=name_role(row), line=line)


@dataclass(slots=True, kw_only=True, frozen=True)
class EntryWindow:
    entry_uuid: str
    context: int

    def select_entries(self, entries: Iterator[TranscriptEntry]) -> list[TranscriptEntry]:
        earlier: deque[TranscriptEntry] = deque(maxlen=self.context)
        target: TranscriptEntry | None = None
        while target is None and (entry := next(entries, None)) is not None:
            if entry.uuid == self.entry_uuid:
                target = entry
                continue

            if entry.is_dialogue:
                earlier.append(entry)

        if target is None:
            return []

        later = islice(filter(attrgetter('is_dialogue'), entries), self.context)
        return [*earlier, target, *later]

    def read_entries(self, transcript: Path) -> list[TranscriptEntry]:
        reader = RowReader()
        needle = self.entry_uuid.encode()
        with open_transcript(transcript) as lines:
            if not any(needle in line for line in lines):
                return []

            lines.seek(0)
            entries = (create_entry(reader.read_line(line), line) for line in lines)
            return self.select_entries(filter(None, entries))

    def create_excerpt(self, session_id: str, entries: list[TranscriptEntry]) -> Excerpt:
        redactions = [redact_text(entry.read_text()) for entry in entries]
        excerpt_entries = [
            ExcerptEntry(
                entry_uuid=entry.uuid,
                at=entry.at,
                role=entry.role,
                text=cut_text(redaction.text),
                is_target=entry.uuid == self.entry_uuid,
            )
            for entry, redaction in zip(entries, redactions, strict=True)
        ]
        masked = sum(redaction.masked for redaction in redactions)
        return Excerpt(session_id=session_id, entries=excerpt_entries, masked=masked)


def read_excerpt(
    config_dir: Path, reference: EntryReference, *, context: int = EXCERPT_CONTEXT
) -> Excerpt:
    transcripts = [
        transcript
        for transcript in list_transcripts(config_dir)
        if transcript.stem == reference.session_id
    ]
    if not transcripts:
        raise SessionNotFoundError(session_id=reference.session_id)

    subagents = chain.from_iterable(map(list_subagent_transcripts, transcripts))
    window = EntryWindow(entry_uuid=reference.entry_uuid, context=max(context, 0))
    found = filter(None, map(window.read_entries, chain(transcripts, subagents)))
    entries = next(found, None)
    if entries is None:
        raise EntryNotFoundError(session_id=reference.session_id, entry_uuid=reference.entry_uuid)

    return window.create_excerpt(reference.session_id, entries)
