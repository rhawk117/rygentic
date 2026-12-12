import sys
from typing import TYPE_CHECKING

import anyio
import pytest

from packages.ruletool.tests.rules import SOUND_RULE

if TYPE_CHECKING:
    from pathlib import Path
    from subprocess import CompletedProcess


@pytest.fixture
def rule_file(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('rule.md')
    path.write_text(SOUND_RULE, encoding='utf-8')
    return path


class TestEntryPoint:
    async def run_validate(self, path: Path) -> CompletedProcess[bytes]:
        command = (sys.executable, '-m', 'rygentic_ruletool.main', 'validate', str(path))
        return await anyio.run_process(command, check=False)

    async def test_the_verdict_reaches_the_shell(self, rule_file: Path) -> None:
        completed = await self.run_validate(rule_file)

        assert completed.returncode == 0
        assert completed.stdout.startswith(b'PASS rule.md')

    async def test_a_missing_target_exits_two(self, rule_file: Path) -> None:
        completed = await self.run_validate(rule_file.with_name('absent.md'))

        assert completed.returncode == 2
        assert b'is not a file or a directory' in completed.stderr
