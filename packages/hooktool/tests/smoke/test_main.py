import shutil
from typing import TYPE_CHECKING

import pytest
from rygentic_hooktool.main import main

from packages.hooktool.tests.hooks import command_handler, hooks_on, on_bash

if TYPE_CHECKING:
    from pathlib import Path

    from packages.hooktool.tests.hooks import HookRoot


@pytest.fixture
def claude_on_path() -> None:
    if shutil.which('claude') is None:
        pytest.skip('Claude Code is not installed')


@pytest.mark.usefixtures('claude_on_path')
class TestValidateWithClaude:
    bogus_type = on_bash({'type': 'bogus', 'command': 'true'})

    def assert_reported_once(self, path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(['validate', str(path)]) == 1

        output = capsys.readouterr().out
        assert output.count('hooks.PreToolUse.0.hooks.0') == 1
        assert "Invalid value 'bogus'" in output

    def test_a_handler_of_a_plugin_file_is_reported_once(
        self, hook_root: HookRoot, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self.assert_reported_once(hook_root.write_plugin(self.bogus_type), capsys)

    def test_a_handler_of_a_settings_file_is_reported_once(
        self, hook_root: HookRoot, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self.assert_reported_once(hook_root.write_settings(self.bogus_type, model='x'), capsys)

    def test_claude_accepts_the_newest_events_and_fields(
        self, hook_root: HookRoot, capsys: pytest.CaptureFixture[str]
    ) -> None:
        handler = command_handler('true', onFailure='block')
        hooks = {**hooks_on('PreSkillShellCommand', handler), **hooks_on('Interrupt', handler)}

        assert main(['validate', str(hook_root.write_settings(hooks))]) == 0
        assert 'PASS' in capsys.readouterr().out
