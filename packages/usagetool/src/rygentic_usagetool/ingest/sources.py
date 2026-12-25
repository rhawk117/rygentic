"""The port through which sources of usage are found and read, and its transcript adapters."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import msgspec
from rygentic_core.errors import UnreadableFileError

from rygentic_usagetool.ingest.discover import (
    SessionFinder,
    find_status,
    find_temp_folders,
    list_subagent_transcripts,
    stamp_file,
)
from rygentic_usagetool.ingest.plan import PARSER_VERSION
from rygentic_usagetool.ingest.transcript import (
    AgentMeta,
    Subagent,
    TranscriptOrigin,
    TranscriptReader,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Iterator
    from typing import BinaryIO

    from rygentic_usagetool.ingest.records import FactBatch, SourceKind
    from rygentic_usagetool.ingest.transcript import TempFolders
    from rygentic_usagetool.locate import RepositoryLocator
    from rygentic_usagetool.scope import Scope

ABSENT_META = 'absent'
META_DECODER = msgspec.json.Decoder(AgentMeta)


@dataclass(slots=True, kw_only=True, frozen=True)
class SourceItem:
    source_id: str
    kind: SourceKind
    session_id: str | None
    path: Path
    fingerprint: str


@runtime_checkable
class UsageSource(Protocol):
    @property
    def kind(self) -> SourceKind: ...

    def discover(self, scope: Scope) -> Iterator[SourceItem]: ...

    def read(self, item: SourceItem) -> FactBatch: ...

    def is_deleted(self, source_id: str) -> bool: ...


@contextmanager
def open_transcript(path: Path) -> Generator[BinaryIO]:
    try:
        with path.open('rb') as lines:
            yield lines
    except OSError as error:
        raise UnreadableFileError(path=path, reason=str(error)) from error


def create_origin(item: SourceItem, session_id: str) -> TranscriptOrigin:
    return TranscriptOrigin(
        source_id=item.source_id,
        session_id=session_id,
        fingerprint=item.fingerprint,
        parser_version=PARSER_VERSION,
        read_at=datetime.now(UTC),
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class TranscriptSource:
    config_dir: Path
    locator: RepositoryLocator
    temp_folders: TempFolders = field(default_factory=find_temp_folders)

    @property
    def kind(self) -> SourceKind:
        return 'transcript'

    def discover(self, scope: Scope) -> Iterator[SourceItem]:
        finder = SessionFinder(
            config_dir=self.config_dir, locator=self.locator, temp_folders=self.temp_folders
        )
        for transcript in finder.find_transcripts(scope):
            if (fingerprint := stamp_file(transcript)) is not None:
                yield SourceItem(
                    source_id=str(transcript),
                    kind=self.kind,
                    session_id=transcript.stem,
                    path=transcript,
                    fingerprint=fingerprint,
                )

    def read(self, item: SourceItem) -> FactBatch:
        reader = TranscriptReader(locator=self.locator, temp_folders=self.temp_folders)
        origin = create_origin(item, item.session_id or item.path.stem)
        with open_transcript(item.path) as lines:
            return reader.read_session(lines, origin)

    def is_deleted(self, source_id: str) -> bool:
        return find_status(Path(source_id)) is None


def find_meta_path(transcript: Path) -> Path:
    return transcript.with_suffix('.meta.json')


def read_meta(item: SourceItem) -> AgentMeta:
    path = find_meta_path(item.path)
    if item.fingerprint.endswith(ABSENT_META) and not path.exists():
        return AgentMeta()

    try:
        return META_DECODER.decode(path.read_bytes())
    except (OSError, msgspec.DecodeError) as error:
        raise UnreadableFileError(path=path, reason=str(error)) from error


@dataclass(slots=True, kw_only=True, frozen=True)
class SubagentSource:
    config_dir: Path
    locator: RepositoryLocator
    temp_folders: TempFolders = field(default_factory=find_temp_folders)

    @property
    def kind(self) -> SourceKind:
        return 'subagent'

    def create_items(self, session_id: str, transcripts: list[Path]) -> Iterator[SourceItem]:
        for transcript in transcripts:
            if (fingerprint := stamp_file(transcript)) is not None:
                meta_fingerprint = stamp_file(find_meta_path(transcript)) or ABSENT_META
                yield SourceItem(
                    source_id=str(transcript),
                    kind=self.kind,
                    session_id=session_id,
                    path=transcript,
                    fingerprint=f'{fingerprint}+{meta_fingerprint}',
                )

    def discover(self, scope: Scope) -> Iterator[SourceItem]:
        finder = SessionFinder(
            config_dir=self.config_dir, locator=self.locator, temp_folders=self.temp_folders
        )
        for session in finder.find_transcripts(scope):
            yield from self.create_items(session.stem, list_subagent_transcripts(session))

    def read(self, item: SourceItem) -> FactBatch:
        reader = TranscriptReader(locator=self.locator, temp_folders=self.temp_folders)
        origin = create_origin(item, item.session_id or '')
        agent_id = item.path.stem.removeprefix('agent-')
        subagent = Subagent(agent_id=agent_id, meta=read_meta(item))
        with open_transcript(item.path) as lines:
            return reader.read_subagent(lines, origin, subagent)

    def is_deleted(self, source_id: str) -> bool:
        return find_status(Path(source_id)) is None
