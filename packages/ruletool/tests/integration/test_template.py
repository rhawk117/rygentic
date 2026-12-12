"""Validates the rule template of the create-rules skill."""

from typing import TYPE_CHECKING

import pytest
from rygentic_core.files import write_files
from rygentic_ruletool.main import main

if TYPE_CHECKING:
    from pathlib import Path

RULE_NAME = '.claude/rules/demo.md'


@pytest.fixture
def filled_rule(repository_root: Path, tmp_path: Path) -> Path:
    skill = repository_root.joinpath('plugins', 'vibe-code', 'skills', 'create-rules')
    template = skill.joinpath('assets', 'instructions.template.md').read_text(encoding='utf-8')
    write_files(tmp_path, {RULE_NAME: template.replace('GLOB_ONE', 'src/**/*.py')})
    return tmp_path.joinpath(RULE_NAME)


class TestRuleTemplate:
    def test_a_filled_template_passes_strict_validation(self, filled_rule: Path) -> None:
        assert main(('validate', str(filled_rule), '--strict')) == 0
