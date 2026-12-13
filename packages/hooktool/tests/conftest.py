from typing import TYPE_CHECKING

import pytest

from packages.hooktool.tests.hooks import HookRoot

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def hook_root(tmp_path: Path) -> HookRoot:
    return HookRoot(root=tmp_path)
