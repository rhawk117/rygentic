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
        groups = [*groups for groups in json.loads(text)['hooks'].values()]
        handlers = [*group['hooks'] for group in groups]
        arguments = [*handler['args'] for handler in handlers]
        return {argument.removeprefix(PROJECT_ROOT): '' for argument in arguments}

    def test_the_example_passes_strict_validation(
        self, repository_root: Path, tmp_path: Path
    ) -> None:
        skill = repository_root.joinpath('plugins', 'cookbook', 'skills', 'create-hooks')
        example = skill.joinpath('assets', 'hooks.example.json').read_text(encoding='utf-8')
        settings = tmp_path.joinpath('.claude', 'settings.json')
        write_files(tmp_path, {'.claude/settings.json': example, **self.list_scripts(example)})

        assert main(('validate', str(settings), '--strict'), FakeValidator()) == 0
