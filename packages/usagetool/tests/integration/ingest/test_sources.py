import os
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_core.errors import UnreadableFileError
from rygentic_usagetool.errors import ArchiveMissingError
from rygentic_usagetool.ingest.discover import find_temp_folders
from rygentic_usagetool.ingest.sources import SubagentSource, TranscriptSource, UsageSource
from rygentic_usagetool.locate import GitRepositoryLocator
from rygentic_usagetool.scope import EverythingScope, Period, RepositoryScope, SessionScope

from packages.usagetool.tests.fakes import lock_transcript
from packages.usagetool.tests.records import REPOSITORY, STARTED_AT
from packages.usagetool.tests.transcripts import build_prompt, build_tool_use, write_transcript

if TYPE_CHECKING:
    from collections.abc import Generator

    from _pytest.mark import ParameterSet
    from rygentic_usagetool.ingest.sources import SourceItem
    from rygentic_usagetool.scope import Scope

    from packages.usagetool.tests.fakes import Lock

PERIOD = Period(start=STARTED_AT, end=STARTED_AT + timedelta(days=7))
EVERYTHING = EverythingScope(period=PERIOD)
META = {'agentType': 'Explore', 'spawnDepth': 1, 'finished': True}


def set_changed_at(path: Path, seconds: float) -> None:
    moment = STARTED_AT.timestamp() + seconds
    os.utime(path, (moment, moment))


@dataclass(slots=True, kw_only=True, frozen=True)
class Archive:
    config_dir: Path

    def add_session(self, session_id: str, cwd: str = REPOSITORY) -> Path:
        path = self.config_dir.joinpath('projects', 'app', f'{session_id}.jsonl')
        write_transcript(path, build_prompt('p1', cwd=cwd))
        set_changed_at(path, 60)
        return path

    def add_subagent(self, session: Path, agent_id: str) -> Path:
        folder = session.with_suffix('').joinpath('subagents', 'deep')
        path = folder.joinpath(f'agent-{agent_id}.jsonl')
        write_transcript(path, build_prompt('p1'), build_tool_use('Bash', {'command': 'ls'}))
        path.with_suffix('.meta.json').write_bytes(msgspec.json.encode(META))
        return path


@dataclass(slots=True, kw_only=True, frozen=True)
class Sources:
    transcripts: TranscriptSource
    subagents: SubagentSource

    def list_names(self, scope: Scope) -> list[str]:
        items = (*self.transcripts.discover(scope), *self.subagents.discover(scope))
        return [item.path.stem for item in items]


def create_sources(config_dir: Path) -> Sources:
    locator = GitRepositoryLocator()
    temp_folders = (PurePath('/scratch'),)
    return Sources(
        transcripts=TranscriptSource(
            config_dir=config_dir, locator=locator, temp_folders=temp_folders
        ),
        subagents=SubagentSource(config_dir=config_dir, locator=locator, temp_folders=temp_folders),
    )


@pytest.fixture
def archive(tmp_path: Path) -> Archive:
    tmp_path.joinpath('projects').mkdir()
    return Archive(config_dir=tmp_path)


@pytest.fixture
def sources(archive: Archive) -> Sources:
    return create_sources(archive.config_dir)


@pytest.fixture
def filled(archive: Archive) -> Archive:
    session = archive.add_session('s1')
    archive.add_subagent(session, 'g1')
    scratch = archive.add_session('s2', '/scratch/run')
    archive.add_subagent(scratch, 'g2')
    archive.add_session('s3', '/work/other')
    return archive


@pytest.fixture
def subagent_item(filled: Archive) -> SourceItem:
    source = create_sources(filled.config_dir).subagents
    (item,) = source.discover(SessionScope(session_id='s1'))
    return item


@dataclass(slots=True, kw_only=True, frozen=True)
class LockedSearch:
    name: str
    lock: Lock
    scope: Scope
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def locked_search_cases() -> pytest.MarkDecorator:
    repository = RepositoryScope(root=Path(REPOSITORY), period=PERIOD)
    regression = (pytest.mark.regression,)
    cases = (
        LockedSearch(
            name='unopenable-repository', lock='unopenable', scope=repository, marks=regression
        ),
        LockedSearch(name='unopenable-everything', lock='unopenable', scope=EVERYTHING),
        LockedSearch(
            name='unenterable-repository', lock='unenterable', scope=repository, marks=regression
        ),
        LockedSearch(
            name='unenterable-everything', lock='unenterable', scope=EVERYTHING, marks=regression
        ),
        LockedSearch(
            name='unenterable-session',
            lock='unenterable',
            scope=SessionScope(session_id='s1'),
            marks=regression,
        ),
    )
    return pytest.mark.parametrize('locked_search', [case.param for case in cases], indirect=True)


@pytest.fixture
def locked_search(request: pytest.FixtureRequest, archive: Archive) -> Generator[LockedSearch]:
    search: LockedSearch = request.param
    with lock_transcript(archive.add_session('s1'), search.lock):
        yield search


@pytest.fixture
def unenterable_session(archive: Archive) -> Generator[Path]:
    transcript = archive.add_session('s1')
    with lock_transcript(transcript, 'unenterable'):
        yield transcript


class TestLockedTranscripts:
    @locked_search_cases()
    def test_it_is_found_and_read_as_unreadable(
        self, sources: Sources, locked_search: LockedSearch
    ) -> None:
        (item,) = sources.transcripts.discover(locked_search.scope)

        with pytest.raises(UnreadableFileError):
            sources.transcripts.read(item)


class TestIsDeleted:
    def test_a_file_that_is_gone_is_deleted(
        self, filled: Archive, sources: Sources, subagent_item: SourceItem
    ) -> None:
        subagent_item.path.unlink()
        transcript = filled.config_dir.joinpath('projects', 'app', 's1.jsonl')
        transcript.unlink()

        assert sources.subagents.is_deleted(subagent_item.source_id)
        assert sources.transcripts.is_deleted(str(transcript))

    def test_a_file_that_is_there_is_not_deleted(
        self, sources: Sources, subagent_item: SourceItem
    ) -> None:
        assert not sources.subagents.is_deleted(subagent_item.source_id)
        assert not sources.transcripts.is_deleted(subagent_item.source_id)

    def test_a_file_that_cannot_be_checked_is_not_deleted(
        self, sources: Sources, unenterable_session: Path
    ) -> None:
        assert not sources.transcripts.is_deleted(str(unenterable_session))
        assert not sources.subagents.is_deleted(str(unenterable_session))


class TestDiscover:
    def test_each_source_is_a_usage_source(self, sources: Sources) -> None:
        assert isinstance(sources.transcripts, UsageSource)
        assert isinstance(sources.subagents, UsageSource)

    @pytest.mark.parametrize(
        ('scope', 'names'),
        [
            pytest.param(SessionScope(session_id='s2'), ['s2', 'agent-g2'], id='session'),
            pytest.param(EVERYTHING, ['s1', 's3', 'agent-g1'], id='everything'),
            pytest.param(
                EverythingScope(period=PERIOD, include_temporary=True),
                ['s1', 's2', 's3', 'agent-g1', 'agent-g2'],
                id='temporary-too',
            ),
            pytest.param(
                RepositoryScope(root=Path(REPOSITORY), period=PERIOD),
                ['s1', 'agent-g1'],
                id='repository',
            ),
        ],
    )
    @pytest.mark.usefixtures('filled')
    def test_it_yields_the_files_of_the_scope(
        self, sources: Sources, scope: Scope, names: list[str]
    ) -> None:
        assert sources.list_names(scope) == names

    def test_a_file_changed_before_the_period_is_left_out_unopened(
        self, filled: Archive, sources: Sources
    ) -> None:
        old = filled.add_session('s4')
        set_changed_at(old, -60)
        old.chmod(0)

        assert 's4' not in sources.list_names(EVERYTHING)

    def test_nothing_else_under_the_config_folder_is_opened(
        self, filled: Archive, sources: Sources
    ) -> None:
        history = write_transcript(filled.config_dir.joinpath('history.jsonl'))
        output = filled.config_dir.joinpath('projects', 'app', 's1', 'tool-results', 'a.jsonl')
        write_transcript(output)
        history.chmod(0)
        output.chmod(0)

        items = tuple(sources.transcripts.discover(EVERYTHING))

        assert [item.path.stem for item in items] == ['s1', 's3']
        assert all(sources.transcripts.read(item).source.rows == 1 for item in items)

    def test_a_missing_projects_folder_is_an_error(self, tmp_path: Path) -> None:
        source = create_sources(tmp_path.joinpath('nowhere')).transcripts

        with pytest.raises(ArchiveMissingError):
            tuple(source.discover(EVERYTHING))

    def test_a_changed_meta_file_changes_the_fingerprint(
        self, sources: Sources, subagent_item: SourceItem
    ) -> None:
        set_changed_at(subagent_item.path.with_suffix('.meta.json'), 120)

        (item,) = sources.subagents.discover(SessionScope(session_id='s1'))

        assert item.fingerprint != subagent_item.fingerprint


class TestRead:
    @pytest.mark.usefixtures('filled')
    def test_a_transcript_gives_its_session(self, sources: Sources) -> None:
        (item,) = sources.transcripts.discover(SessionScope(session_id='s1'))

        batch = sources.transcripts.read(item)

        source = batch.source
        assert (source.source_id, source.kind) == (str(item.path), 'transcript')
        assert (source.rows, source.skipped_rows, source.unknown_types) == (1, 0, 0)
        assert [session.session_id for session in batch.sessions] == ['s1']

    def test_a_subagent_gives_its_agent(self, sources: Sources, subagent_item: SourceItem) -> None:
        batch = sources.subagents.read(subagent_item)

        (agent,) = batch.agents
        assert (agent.agent_id, agent.session_id, agent.agent_type) == ('g1', 's1', 'Explore')
        assert [call.agent_id for call in batch.calls] == ['g1']

    def test_a_subagent_without_a_meta_file_is_still_read(
        self, sources: Sources, subagent_item: SourceItem
    ) -> None:
        subagent_item.path.with_suffix('.meta.json').unlink()
        (item,) = sources.subagents.discover(SessionScope(session_id='s1'))

        (agent,) = sources.subagents.read(item).agents

        assert agent.agent_type == 'unknown'

    @pytest.mark.parametrize('suffix', ['.jsonl', '.meta.json'])
    def test_a_file_that_disappears_is_unreadable(
        self, sources: Sources, subagent_item: SourceItem, suffix: str
    ) -> None:
        subagent_item.path.with_suffix(suffix).unlink()

        with pytest.raises(UnreadableFileError):
            sources.subagents.read(subagent_item)


def test_the_system_temp_folders_are_compared() -> None:
    assert PurePath('/private/tmp') in find_temp_folders()
