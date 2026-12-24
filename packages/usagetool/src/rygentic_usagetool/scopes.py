"""Lists the repositories that have live transcripts or saved sessions."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import chain
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec

from rygentic_usagetool.ingest.discover import (
    SessionFinder,
    find_session_folder,
    list_subagent_transcripts,
)
from rygentic_usagetool.ingest.transcript import is_temporary
from rygentic_usagetool.scope import EverythingScope, Period

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from os import stat_result
    from pathlib import Path

    from rygentic_usagetool.ingest.sources import TranscriptSource
    from rygentic_usagetool.ingest.transcript import TempFolders
    from rygentic_usagetool.locate import RepositoryLocator
    from rygentic_usagetool.store import UsageTables

ALL_TIME = Period(start=datetime.min.replace(tzinfo=UTC), end=datetime.max.replace(tzinfo=UTC))


class RepositorySummary(msgspec.Struct, frozen=True, kw_only=True):
    repository: str
    is_temporary: bool
    sessions: int
    first_at: datetime
    last_at: datetime
    source_bytes: int


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionSighting:
    repository: str
    session_id: str
    is_temporary: bool
    first_at: datetime
    last_at: datetime
    source_bytes: int = 0


def find_status(path: Path) -> stat_result | None:
    try:
        return path.stat()
    except FileNotFoundError:
        return None


def sight_transcript(
    transcript: Path, repository: str, *, temporary: bool
) -> SessionSighting | None:
    files = (transcript, *list_subagent_transcripts(transcript))
    statuses = list(filter(None, map(find_status, files)))
    if not statuses:
        return None

    changed_at = [status.st_mtime for status in statuses]
    return SessionSighting(
        repository=repository,
        session_id=transcript.stem,
        is_temporary=temporary,
        first_at=datetime.fromtimestamp(min(changed_at), UTC),
        last_at=datetime.fromtimestamp(max(changed_at), UTC),
        source_bytes=sum(status.st_size for status in statuses),
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class LiveSessions:
    config_dir: Path
    locator: RepositoryLocator
    temp_folders: TempFolders

    def group_by_folder(self) -> dict[str, list[Path]]:
        finder = SessionFinder(
            config_dir=self.config_dir, locator=self.locator, temp_folders=self.temp_folders
        )
        everything = EverythingScope(period=ALL_TIME, include_temporary=True)
        transcripts_by_folder: defaultdict[str, list[Path]] = defaultdict(list)
        for transcript in finder.find_transcripts(everything):
            if (folder := find_session_folder(transcript)) is not None:
                transcripts_by_folder[folder].append(transcript)

        return transcripts_by_folder

    def sight_folder(self, folder: str, transcripts: list[Path]) -> Iterator[SessionSighting]:
        repository = self.locator.locate(folder)
        temporary = is_temporary(folder, self.temp_folders)
        sightings = (
            sight_transcript(transcript, repository, temporary=temporary)
            for transcript in transcripts
        )
        return filter(None, sightings)

    def list_sightings(self) -> Iterator[SessionSighting]:
        folders = self.group_by_folder()
        return chain.from_iterable(
            map(self.sight_folder, folders.keys(), folders.values(), strict=True)
        )


def list_saved_sightings(tables: UsageTables) -> Iterator[SessionSighting]:
    for row in tables.sessions.iter_rows(named=True):
        if row['repository']:
            yield SessionSighting(
                repository=row['repository'],
                session_id=row['session_id'],
                is_temporary=row['is_temporary'],
                first_at=row['started_at'],
                last_at=row['ended_at'],
            )


def summarize_repository(repository: str, sightings: list[SessionSighting]) -> RepositorySummary:
    return RepositorySummary(
        repository=repository,
        is_temporary=all(map(attrgetter('is_temporary'), sightings)),
        sessions=len(set(map(attrgetter('session_id'), sightings))),
        first_at=min(map(attrgetter('first_at'), sightings)),
        last_at=max(map(attrgetter('last_at'), sightings)),
        source_bytes=sum(map(attrgetter('source_bytes'), sightings)),
    )


def group_by_repository(sightings: Iterable[SessionSighting]) -> dict[str, list[SessionSighting]]:
    grouped: defaultdict[str, list[SessionSighting]] = defaultdict(list)
    for sighting in sightings:
        grouped[sighting.repository].append(sighting)

    return grouped


def summarize_repositories(
    source: TranscriptSource, tables: UsageTables | None = None
) -> list[RepositorySummary]:
    live_sessions = LiveSessions(
        config_dir=source.config_dir, locator=source.locator, temp_folders=source.temp_folders
    )
    live = live_sessions.list_sightings()
    saved = () if tables is None else list_saved_sightings(tables)
    grouped = group_by_repository(chain(live, saved))
    summaries = map(summarize_repository, grouped.keys(), grouped.values(), strict=True)
    by_name = sorted(summaries, key=attrgetter('repository'))
    return sorted(by_name, key=attrgetter('last_at'), reverse=True)
