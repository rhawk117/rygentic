"""Finds the transcript files under a configuration folder that a scope takes in."""

import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from rygentic_usagetool.errors import ArchiveMissingError
from rygentic_usagetool.ingest.rows import RowReader
from rygentic_usagetool.ingest.transcript import SessionOverview, is_temporary
from rygentic_usagetool.scope import RepositoryScope, SessionScope

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from datetime import datetime
    from os import stat_result

    from rygentic_usagetool.ingest.transcript import TempFolders
    from rygentic_usagetool.locate import RepositoryLocator
    from rygentic_usagetool.scope import Scope


UNREADABLE_STAMP = 'unreadable'


def find_temp_folders() -> TempFolders:
    return (
        PurePath(tempfile.gettempdir()),
        PurePath('/tmp'),  # noqa: S108 -- only compared with, never written to
        PurePath('/private/tmp'),
        PurePath('/var/folders'),
        PurePath('/private/var/folders'),
    )


def find_status(path: Path) -> stat_result | OSError | None:
    try:
        return path.stat()
    except FileNotFoundError, NotADirectoryError:
        return None
    except OSError as error:
        return error


def stamp_file(path: Path) -> str | None:
    status = find_status(path)
    if status is None:
        return None

    if isinstance(status, OSError):
        return UNREADABLE_STAMP

    return f'{status.st_size}:{status.st_mtime_ns}'


def is_changed_since(path: Path, moment: datetime) -> bool:
    status = find_status(path)
    if status is None:
        return False

    if isinstance(status, OSError):
        return True

    return status.st_mtime >= moment.timestamp()


def find_folder(lines: Iterable[bytes]) -> str | None:
    overview = SessionOverview()
    rows = RowReader().read_rows(lines)
    while overview.cwd is None and (row := next(rows, None)) is not None:
        overview.add_row(row)

    return overview.folder


def read_session_folder(transcript: Path) -> str | None:
    with transcript.open('rb') as lines:
        return find_folder(lines)


def find_session_folder(transcript: Path) -> str | None:
    try:
        return read_session_folder(transcript)
    except OSError:
        return None


def list_transcripts(config_dir: Path) -> list[Path]:
    projects = config_dir.joinpath('projects')
    if not projects.is_dir():
        raise ArchiveMissingError(path=projects)

    return sorted(projects.glob('*/*.jsonl'))


def list_subagent_transcripts(transcript: Path) -> list[Path]:
    subagents = transcript.with_suffix('').joinpath('subagents')
    return sorted(subagents.glob('**/agent-*.jsonl'))


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionFinder:
    config_dir: Path
    locator: RepositoryLocator
    temp_folders: TempFolders

    def is_of_repository(self, transcript: Path, root: Path) -> bool:
        try:
            folder = read_session_folder(transcript)
        except OSError:
            return True

        return folder is not None and Path(self.locator.locate(folder)) == root

    def is_temporary_session(self, transcript: Path) -> bool:
        folder = find_session_folder(transcript)
        return folder is not None and is_temporary(folder, self.temp_folders)

    def is_in_scope(self, transcript: Path, scope: Scope) -> bool:
        if isinstance(scope, SessionScope):
            return transcript.stem == scope.session_id

        if not is_changed_since(transcript, scope.period.start):
            return False

        if isinstance(scope, RepositoryScope):
            return self.is_of_repository(transcript, scope.root)

        return scope.include_temporary or not self.is_temporary_session(transcript)

    def find_transcripts(self, scope: Scope) -> Iterator[Path]:
        for transcript in list_transcripts(self.config_dir):
            if self.is_in_scope(transcript, scope):
                yield transcript
