from typing import TYPE_CHECKING

import pytest

from packages.agenttool.tests.agents import AgentRoot

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def agent_root(tmp_path: Path) -> AgentRoot:
    return AgentRoot(root=tmp_path)
