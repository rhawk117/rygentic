from typing import TYPE_CHECKING

import pytest
from rygentic_core.errors import StagingFailedError, UnreadableFileError
from rygentic_core.files import plugin_texts, read_text_file, staged_files

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def undecodable_file(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('notes.md')
    path.write_bytes(b'\xff\xfe\x00bad')
    return path


class TestReadTextFile:
    def test_a_file_that_is_not_utf8_is_named(self, undecodable_file: Path) -> None:
        with pytest.raises(UnreadableFileError) as raised:
            read_text_file(undecodable_file)

        assert raised.value.path == undecodable_file

    def test_a_missing_file_is_named(self, tmp_path: Path) -> None:
        with pytest.raises(UnreadableFileError) as raised:
            read_text_file(tmp_path.joinpath('absent.md'))

        assert raised.value.path.name == 'absent.md'


class TestStagedFiles:
    texts = plugin_texts({'agents/review/demo.md': 'caf\xe9\n'})

    def relative_files(self, root: Path) -> list[str]:
        return sorted(
            path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file()
        )

    def test_a_staged_plugin_holds_its_manifest_and_the_given_texts(self) -> None:
        with staged_files(self.texts) as root:
            files = self.relative_files(root)
            text = root.joinpath('agents/review/demo.md').read_text(encoding='utf-8')

        assert files == ['.claude-plugin/plugin.json', 'agents/review/demo.md']
        assert text == 'caf\xe9\n'

    def test_the_copies_are_gone_afterwards(self) -> None:
        with staged_files(self.texts) as root:
            assert root.is_dir()

        assert not root.exists()

    def test_a_copy_that_cannot_be_written_is_not_checked(self) -> None:
        with pytest.raises(StagingFailedError), staged_files({'a': '', 'a/b': ''}):
            pytest.fail('the copies were handed out')
