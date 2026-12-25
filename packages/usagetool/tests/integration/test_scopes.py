import os
from copy import replace
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import PurePath
from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.errors import ArchiveMissingError
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.ingest.sources import TranscriptSource
from rygentic_usagetool.scopes import summarize_repositories
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.fakes import lock_transcript
from packages.usagetool.tests.records import STARTED_AT, build_session, build_source
from packages.usagetool.tests.transcripts import build_prompt, write_transcript

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from rygentic_usagetool.scopes import RepositorySummary
    from rygentic_usagetool.store import UsageTables


def later(seconds: int) -> float:
    return (STARTED_AT + timedelta(seconds=seconds)).timestamp()


def write_changed(path: Path, cwd: str, seconds: int) -> int:
    write_transcript(path, build_prompt('p1', cwd=cwd))
    os.utime(path, (later(seconds), later(seconds)))
    return path.stat().st_size


@dataclass(slots=True, kw_only=True, frozen=True)
class CountingLocator:
    located: list[str] = field(default_factory=list)

    def locate(self, cwd: str) -> str:
        self.located.append(cwd)
        return cwd.removesuffix('/sub')


@dataclass(slots=True, kw_only=True, frozen=True)
class Archive:
    source: TranscriptSource
    locator: CountingLocator
    app_bytes: int

    def summarize(self, tables: UsageTables | None = None) -> list[RepositorySummary]:
        return summarize_repositories(self.source, tables)


def create_source(config_dir: Path, locator: CountingLocator) -> TranscriptSource:
    return TranscriptSource(
        config_dir=config_dir, locator=locator, temp_folders=(PurePath('/scratch'),)
    )


@pytest.fixture
def archive(tmp_path: Path) -> Archive:
    project = tmp_path.joinpath('projects', 'app')
    sizes = (
        write_changed(project.joinpath('s1.jsonl'), '/work/app', 10),
        write_changed(project.joinpath('s2.jsonl'), '/work/app', 30),
        write_changed(project.joinpath('s1', 'subagents', 'agent-g1.jsonl'), '/work/app', 50),
    )
    write_changed(project.joinpath('s3.jsonl'), '/scratch/run', 90)
    write_changed(project.joinpath('s4.jsonl'), '/work/app/sub', 20)
    project.joinpath('empty.jsonl').write_bytes(b'')
    locator = CountingLocator()
    extra = project.joinpath('s4.jsonl').stat().st_size
    return Archive(
        source=create_source(tmp_path, locator), locator=locator, app_bytes=sum(sizes) + extra
    )


@pytest.fixture
def saved_tables() -> UsageTables:
    saved = (
        replace(build_session('s1'), repository='/work/app'),
        replace(
            build_session('old'),
            repository='/work/gone',
            started_at=STARTED_AT - timedelta(days=30),
            ended_at=STARTED_AT - timedelta(days=29),
        ),
    )
    batch = FactBatch(source=build_source(), sessions=saved)
    return create_tables([batch])


@pytest.fixture
def partly_locked(tmp_path: Path) -> Generator[TranscriptSource]:
    projects = tmp_path.joinpath('projects')
    write_changed(projects.joinpath('open', 's1.jsonl'), '/work/app', 10)
    closed = projects.joinpath('closed', 's2.jsonl')
    write_changed(closed, '/work/closed', 20)
    with lock_transcript(closed, 'unenterable'):
        yield create_source(tmp_path, CountingLocator())


class TestSummarizeRepositories:
    @pytest.mark.regression
    def test_a_transcript_that_cannot_be_checked_is_left_out(
        self, partly_locked: TranscriptSource
    ) -> None:
        summaries = summarize_repositories(partly_locked)

        assert [summary.repository for summary in summaries] == ['/work/app']

    def test_live_repositories_are_listed_latest_first(self, archive: Archive) -> None:
        scratch, app = archive.summarize()

        assert (scratch.repository, scratch.is_temporary, scratch.sessions) == (
            '/scratch/run',
            True,
            1,
        )
        assert (app.repository, app.is_temporary, app.sessions) == ('/work/app', False, 3)
        assert (app.first_at.timestamp(), app.last_at.timestamp()) == (later(10), later(50))
        assert app.source_bytes == archive.app_bytes

    def test_saved_sessions_are_counted_once(
        self, archive: Archive, saved_tables: UsageTables
    ) -> None:
        _, app, gone = archive.summarize(saved_tables)

        assert (app.sessions, app.first_at) == (3, STARTED_AT)
        assert (gone.repository, gone.sessions, gone.source_bytes) == ('/work/gone', 1, 0)

    def test_each_folder_is_located_once(self, archive: Archive) -> None:
        archive.summarize()

        assert sorted(archive.locator.located) == ['/scratch/run', '/work/app', '/work/app/sub']

    def test_a_missing_projects_folder_is_an_error(self, tmp_path: Path) -> None:
        source = create_source(tmp_path, CountingLocator())

        with pytest.raises(ArchiveMissingError):
            summarize_repositories(source)
