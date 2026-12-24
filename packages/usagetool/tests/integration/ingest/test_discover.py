from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.errors import ArchiveMissingError
from rygentic_usagetool.ingest.discover import (
    SessionFinder,
    is_changed_since,
    list_transcripts,
    stamp_file,
)
from rygentic_usagetool.locate import GitRepositoryLocator
from rygentic_usagetool.scope import Period, RepositoryScope

from packages.usagetool.tests.fakes import lock_transcript
from packages.usagetool.tests.records import REPOSITORY, STARTED_AT
from packages.usagetool.tests.transcripts import build_prompt, write_transcript

if TYPE_CHECKING:
    from collections.abc import Generator


@pytest.fixture
def transcript(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('projects', 'app', 's1.jsonl')
    return write_transcript(path, build_prompt('p1'))


@pytest.fixture
def unchecked_transcript(transcript: Path) -> Generator[Path]:
    with lock_transcript(transcript, 'unenterable'):
        yield transcript


class TestListTranscripts:
    def test_it_lists_the_project_transcripts_in_order(
        self, tmp_path: Path, transcript: Path
    ) -> None:
        other = write_transcript(tmp_path.joinpath('projects', 'aaa', 's2.jsonl'))
        write_transcript(tmp_path.joinpath('projects', 'app', 's1', 'tool-results', 'a.jsonl'))
        write_transcript(tmp_path.joinpath('history.jsonl'))

        assert list_transcripts(tmp_path) == [other, transcript]

    def test_a_missing_projects_folder_is_an_error(self, tmp_path: Path) -> None:
        with pytest.raises(ArchiveMissingError):
            list_transcripts(tmp_path)


@pytest.fixture
def folderless_finder(tmp_path: Path) -> SessionFinder:
    path = tmp_path.joinpath('projects', 'app', 's1.jsonl')
    write_transcript(path, build_prompt('p1', cwd=''))
    return SessionFinder(config_dir=tmp_path, locator=GitRepositoryLocator(), temp_folders=())


class TestSessionFinder:
    def test_a_transcript_that_names_no_folder_is_of_no_repository(
        self, folderless_finder: SessionFinder
    ) -> None:
        period = Period(start=STARTED_AT, end=STARTED_AT + timedelta(days=7))
        scope = RepositoryScope(root=Path(REPOSITORY), period=period)

        assert list(folderless_finder.find_transcripts(scope)) == []


class TestFileStatus:
    @pytest.mark.regression
    def test_an_unchecked_file_gets_a_stamp_no_real_file_has(
        self, unchecked_transcript: Path
    ) -> None:
        assert stamp_file(unchecked_transcript) == 'unreadable'

    @pytest.mark.regression
    def test_an_unchecked_file_counts_as_changed(self, unchecked_transcript: Path) -> None:
        assert is_changed_since(unchecked_transcript, STARTED_AT)

    @pytest.mark.parametrize('relative', ['gone.jsonl', 's1.jsonl/below-a-file.jsonl'])
    def test_a_missing_file_has_no_stamp_and_no_change(
        self, transcript: Path, relative: str
    ) -> None:
        path = transcript.parent.joinpath(relative)

        assert stamp_file(path) is None
        assert not is_changed_since(path, STARTED_AT)
