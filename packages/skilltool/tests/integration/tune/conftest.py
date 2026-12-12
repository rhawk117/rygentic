from typing import TYPE_CHECKING

import pytest

from packages.skilltool.tests.integration.tune.library_files import write_sample_library

if TYPE_CHECKING:
    from pathlib import Path

    from packages.skilltool.tests.integration.tune.library_files import LibraryFiles


@pytest.fixture
def library_files(tmp_path: Path) -> LibraryFiles:
    return write_sample_library(tmp_path.joinpath('library'))
