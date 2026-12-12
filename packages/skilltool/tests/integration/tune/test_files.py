import stat
import tempfile
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.errors import NotUtf8Error
from rygentic_skilltool.tune.files import read_utf8, write_atomically

from packages.skilltool.tests.integration.tune.full_disk import FullDisk

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def shared_file(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('SKILL.md')
    path.write_bytes(b'old')
    path.chmod(0o644)
    return path


@pytest.fixture
def unreplaceable_target(tmp_path: Path) -> Path:
    target = tmp_path.joinpath('state.json')
    target.mkdir()
    return target


@pytest.fixture
def latin_1_file(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('SKILL.md')
    path.write_bytes(b'caf\xe9')
    return path


class TestWriteAtomically:
    shared_mode = 0o644
    disks = st.builds(FullDisk, kept_bytes=st.integers(min_value=0, max_value=64))

    def target_holding(self, directory: Path, data: bytes) -> Path:
        path = directory.joinpath('state.json')
        path.write_bytes(data)
        return path

    @given(old=st.binary(), new=st.binary())
    def test_a_finished_write_leaves_only_the_new_bytes(
        self, tmp_path_factory: pytest.TempPathFactory, old: bytes, new: bytes
    ) -> None:
        path = self.target_holding(tmp_path_factory.mktemp('finished'), old)

        write_atomically(path, new)

        assert path.read_bytes() == new
        assert list(path.parent.iterdir()) == [path]

    @given(old=st.binary(), disk=disks)
    def test_a_full_disk_leaves_only_the_old_bytes(
        self, tmp_path_factory: pytest.TempPathFactory, old: bytes, disk: FullDisk
    ) -> None:
        path = self.target_holding(tmp_path_factory.mktemp('torn'), old)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(tempfile, 'NamedTemporaryFile', disk.open_staging)
            with pytest.raises(OSError, match='simulated full disk'):
                write_atomically(path, b'a longer replacement')

        assert path.read_bytes() == old
        assert list(path.parent.iterdir()) == [path]

    def test_a_failed_replace_leaves_no_staging_file(self, unreplaceable_target: Path) -> None:
        with pytest.raises(OSError, match=unreplaceable_target.name):
            write_atomically(unreplaceable_target, b'new')

        assert list(unreplaceable_target.parent.iterdir()) == [unreplaceable_target]

    def test_the_permissions_of_the_target_are_kept(self, shared_file: Path) -> None:
        write_atomically(shared_file, b'new')

        assert stat.S_IMODE(shared_file.stat().st_mode) == self.shared_mode


class TestReadUtf8:
    def test_a_file_in_another_encoding_is_refused(self, latin_1_file: Path) -> None:
        with pytest.raises(NotUtf8Error):
            read_utf8(latin_1_file)
