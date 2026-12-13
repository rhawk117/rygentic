from typing import TYPE_CHECKING

import pytest

from packages.skilltool.tests.agent import ScriptedAgent
from packages.skilltool.tests.skills import SkillRoot

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def scripted_agent() -> ScriptedAgent:
    return ScriptedAgent()


@pytest.fixture
def skill_root(tmp_path: Path) -> SkillRoot:
    return SkillRoot(root=tmp_path)
