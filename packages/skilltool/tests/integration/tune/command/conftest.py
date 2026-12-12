from typing import TYPE_CHECKING

import pytest

from packages.skilltool.tests.integration.tune.fake_claude import FakeBehavior
from packages.skilltool.tests.integration.tune.launchers import write_fake_claude
from packages.skilltool.tests.integration.tune.tuning_cli import HostAgent, TuningCli

if TYPE_CHECKING:
    from pathlib import Path

    from packages.skilltool.tests.agent import ScriptedAgent
    from packages.skilltool.tests.integration.tune.library_files import LibraryFiles


@pytest.fixture
def fake_claude(tmp_path: Path) -> Path:
    return write_fake_claude(tmp_path.joinpath('claude'), FakeBehavior())


@pytest.fixture
def tuning_cli(
    tmp_path: Path, library_files: LibraryFiles, capsys: pytest.CaptureFixture[str]
) -> TuningCli:
    return TuningCli(workdir=tmp_path, library=library_files, capsys=capsys)


@pytest.fixture
def host_agent(
    tuning_cli: TuningCli, scripted_agent: ScriptedAgent, fake_claude: Path
) -> HostAgent:
    return HostAgent(cli=tuning_cli, agent=scripted_agent, claude=fake_claude)
