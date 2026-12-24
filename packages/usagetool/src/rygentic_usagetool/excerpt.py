"""Reads the entries around one entry of a live transcript, with likely secrets masked."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from itertools import chain, islice
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec

from rygentic_usagetool.errors import EntryNotFoundError, SessionNotFoundError
from rygentic_usagetool.ingest.discover import SessionFinder, list_subagent_transcripts
from rygentic_usagetool.ingest.rows import (
    AssistantRow,
    AttachmentRow,
    RowReader,
    SystemRow,
    UserRow,
)
from rygentic_usagetool.ingest.sources import open_transcript
from rygentic_usagetool.locate import GitRepositoryLocator
from rygentic_usagetool.redact import redact_text
from rygentic_usagetool.scope import SessionScope

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from rygentic_usagetool.analyze.model import EntryReference
    from rygentic_usagetool.ingest.rows import Row

TEXT_LIMIT = 2000
DIALOGUE_ROLES = frozenset({'user', 'assistant'})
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


class TextBlock(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    type: str | None = None
    text: str | None = None
    name: str | None = None
    input: object = None
    content: str | tuple[TextBlock, ...] | None = None


class TextMessage(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    content: str | tuple[TextBlock, ...] | None = None


class TextRow(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    message: TextMessage | None = None


TEXT_ROW_DECODER = msgspec.json.Decoder(TextRow)


def cut_text(text: str) -> str:
    if len(text) <= TEXT_LIMIT:
        return text

    half = TEXT_LIMIT // 2
    return f'{text[:half]}\n[cut {len(text) - TEXT_LIMIT} characters]\n{text[-half:]}'


def render_value(value: object) -> str:
    return value if isinstance(value, str) else msgspec.json.encode(value).decode()


def render_input(tool_input: object) -> str:
    if not isinstance(tool_input, dict):
        return render_value(tool_input)

    return '\n'.join(f'{name}: {render_value(value)}' for name, value in tool_input.items())


def render_block(block: TextBlock) -> str:
    if block.type == 'text':
        return block.text or ''

    if block.type == 'tool_use':
        return f'{block.name}\n{render_input(block.input)}'

    if block.type == 'tool_result':
        return render_content(block.content)

    return ''


def render_content(content: str | tuple[TextBlock, ...] | None) -> str:
    if isinstance(content, str):
        return content

    return '\n'.join(filter(None, map(render_block, content or ())))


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

        message = TEXT_ROW_DECODER.decode(self.line).message
        return render_content(message.content) if message else ''


def create_entry(row: Row | None, line: bytes) -> TranscriptEntry | None:
    if not isinstance(row, UserRow | AssistantRow | SystemRow | AttachmentRow):
        return None

    if row.uuid is None or row.timestamp is None:
        return None

    return TranscriptEntry(uuid=row.uuid, at=row.timestamp, role=ROLES[type(row)], line=line)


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


def find_transcripts(config_dir: Path, session_id: str) -> list[Path]:
    finder = SessionFinder(config_dir=config_dir, locator=GitRepositoryLocator(), temp_folders=())
    return list(finder.find_transcripts(SessionScope(session_id=session_id)))


def read_excerpt(config_dir: Path, reference: EntryReference, *, context: int = 3) -> Excerpt:
    transcripts = find_transcripts(config_dir, reference.session_id)
    if not transcripts:
        raise SessionNotFoundError(session_id=reference.session_id)

    subagents = chain.from_iterable(map(list_subagent_transcripts, transcripts))
    window = EntryWindow(entry_uuid=reference.entry_uuid, context=max(context, 0))
    found = filter(None, map(window.read_entries, chain(transcripts, subagents)))
    entries = next(found, None)
    if entries is None:
        raise EntryNotFoundError(session_id=reference.session_id, entry_uuid=reference.entry_uuid)

    return window.create_excerpt(reference.session_id, entries)
