"""Stand-ins for the usage store and sources, locked transcripts and batches of tied rows."""

from contextlib import contextmanager
from copy import replace
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Self

import msgspec
from rygentic_usagetool.ingest.sources import SourceItem
from rygentic_usagetool.scope import EverythingScope, SessionScope
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import build_batch

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Iterator

    from rygentic_usagetool.ingest.records import FactBatch, SourceKind
    from rygentic_usagetool.scope import Scope
    from rygentic_usagetool.store import UsageTables


type Lock = Literal['unopenable', 'unenterable']


@contextmanager
def lock_transcript(transcript: Path, lock: Lock) -> Generator[None]:
    path = transcript if lock == 'unopenable' else transcript.parent
    locked_mode = 0 if lock == 'unopenable' else 0o400
    mode = path.stat().st_mode
    path.chmod(locked_mode)
    try:
        yield
    finally:
        path.chmod(mode)


def build_tied_batch(row_ids: Iterable[str]) -> FactBatch:
    batch = build_batch('s1')
    row_ids = tuple(row_ids)
    turns = tuple(msgspec.structs.replace(batch.turns[0], turn_id=row_id) for row_id in row_ids)
    calls = tuple(msgspec.structs.replace(batch.calls[0], call_id=row_id) for row_id in row_ids)
    return replace(batch, turns=turns, calls=calls)


def mark_transcript(batch: FactBatch, *, has_transcript: bool) -> FactBatch:
    sessions = tuple(
        msgspec.structs.replace(session, has_transcript=has_transcript)
        for session in batch.sessions
    )
    return replace(batch, sessions=sessions)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryUsageStore:
    batches: dict[str, FactBatch] = field(default_factory=dict)
    problem: Exception | None = None

    def prepare(self) -> None:
        if self.problem:
            raise self.problem

    def load(self) -> UsageTables:
        return create_tables(self.batches.values())

    def mark_transcripts(self, source_ids: Iterable[str], *, has_transcript: bool) -> None:
        for source_id in self.batches.keys() & set(source_ids):
            self.batches[source_id] = mark_transcript(
                self.batches[source_id], has_transcript=has_transcript
            )

    def replace(
        self,
        batches: Iterable[FactBatch],
        *,
        found: Iterable[str] = (),
        deleted: Iterable[str] = (),
    ) -> None:
        self.batches.update({batch.source.source_id: batch for batch in batches})
        self.mark_transcripts(found, has_transcript=True)
        self.mark_transcripts(deleted, has_transcript=False)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryUsageSource:
    kind: SourceKind = 'transcript'
    batches: dict[str, FactBatch] = field(default_factory=dict)
    temporary_ids: set[str] = field(default_factory=set)
    problems: dict[str, Exception] = field(default_factory=dict)
    reads: list[str] = field(default_factory=list)

    def add(self, *batches: FactBatch) -> Self:
        self.batches.update({batch.source.source_id: batch for batch in batches})
        return self

    def remove(self, source_id: str) -> None:
        self.batches.pop(source_id)

    def is_in_scope(self, batch: FactBatch, scope: Scope) -> bool:
        if isinstance(scope, SessionScope):
            return batch.source.session_id == scope.session_id

        if isinstance(scope, EverythingScope) and not scope.include_temporary:
            return batch.source.source_id not in self.temporary_ids

        return True

    def discover(self, scope: Scope) -> Iterator[SourceItem]:
        for batch in self.batches.values():
            if self.is_in_scope(batch, scope):
                yield SourceItem(
                    source_id=batch.source.source_id,
                    kind=self.kind,
                    session_id=batch.source.session_id,
                    path=Path(batch.source.source_id),
                    fingerprint=batch.source.fingerprint,
                )

    def read(self, item: SourceItem) -> FactBatch:
        self.reads.append(item.source_id)
        if problem := self.problems.get(item.source_id):
            raise problem

        return self.batches[item.source_id]

    def is_deleted(self, source_id: str) -> bool:
        return source_id not in self.batches
