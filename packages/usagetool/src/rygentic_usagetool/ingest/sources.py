"""The port through which sources of usage are found and read."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from rygentic_usagetool.ingest.records import FactBatch, SourceKind
    from rygentic_usagetool.scope import Scope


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
