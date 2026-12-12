"""Validates the example hooks file of the create-hooks skill."""

import json
from typing import TYPE_CHECKING

from rygentic_core.files import write_files
from rygentic_hooktool.main import main

from packages.hooktool.tests.fakes import FakeValidator

if TYPE_CHECKING:
    from pathlib import Path

PROJECT_ROOT = '${CLAUDE_PROJECT_DIR}/'


class TestExampleHooks:
    def list_scripts(self, text: str) -> dict[str, str]:
        groups = [group for groups in json.loads(text)['hooks'].values() for group in groups]
        handlers = [handler for group in groups for handler in group['hooks']]
        arguments = [argument for handler in handlers for argument in handler['args']]
        return {argument.removeprefix(PROJECT_ROOT): '' for argument in arguments}

    def test_the_example_passes_strict_validation(
        self, repository_root: Path, tmp_path: Path
    ) -> None:
        skill = repository_root.joinpath('plugins', 'vibe-code', 'skills', 'create-hooks')
        example = skill.joinpath('assets', 'hooks.example.json').read_text(encoding='utf-8')
        settings = tmp_path.joinpath('.claude', 'settings.json')
        write_files(tmp_path, {'.claude/settings.json': example, **self.list_scripts(example)})

        assert main(('validate', str(settings), '--strict'), FakeValidator()) == 0
