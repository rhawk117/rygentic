from typing import TYPE_CHECKING

import pytest
from rygentic_core.files import write_files
from rygentic_ruletool.files import find_instruction_files

if TYPE_CHECKING:
    from pathlib import Path


class TestFindInstructionFiles:
    read = frozenset({
        '.claude/AGENTS.md',
        '.claude/CLAUDE.md',
        '.claude/rules/a/b.md',
        '.claude/rules/c.md',
        'AGENTS.md',
        'CLAUDE.local.md',
        'CLAUDE.md',
    })
    not_read = frozenset({
        '.claude/rules/notes.txt',
        '.github/instructions/a.instructions.md',
        'README.md',
        'src/CLAUDE.md',
    })

    def test_only_the_files_that_load_from_the_root_are_found(self, tmp_path: Path) -> None:
        write_files(tmp_path, dict.fromkeys((*self.read, *self.not_read), 'Text.'))

        assert {entry.name for entry in find_instruction_files(tmp_path)} == self.read

    @pytest.mark.regression
    def test_rules_in_a_linked_directory_are_found_once(self, tmp_path: Path) -> None:
        write_files(tmp_path, {'project/.claude/rules/a.md': 'A', 'shared/b.md': 'B'})
        rules = tmp_path.joinpath('project/.claude/rules')
        rules.joinpath('shared').symlink_to(tmp_path.joinpath('shared'))
        rules.joinpath('0-loop').symlink_to(rules)

        found = find_instruction_files(tmp_path.joinpath('project'))

        assert [entry.name for entry in found] == [
            '.claude/rules/a.md',
            '.claude/rules/shared/b.md',
        ]

    def test_an_empty_project_has_none(self, tmp_path: Path) -> None:
        assert find_instruction_files(tmp_path) == []
