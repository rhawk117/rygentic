from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.files import write_files
from rygentic_ruletool.audit import find_unread_agents_files
from rygentic_ruletool.files import find_instruction_files

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.mark import ParameterSet


@dataclass(slots=True, kw_only=True, frozen=True)
class AgentsProject:
    name: str
    files: dict[str, str]
    unread: list[str]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def agents_project_cases() -> pytest.MarkDecorator:
    alone = AgentsProject(name='alone', files={'AGENTS.md': 'A'}, unread=[])
    unread = AgentsProject(
        name='beside-claude-md', files={'AGENTS.md': 'A', 'CLAUDE.md': 'C'}, unread=['AGENTS.md']
    )
    local = AgentsProject(
        name='beside-claude-local-md',
        files={'AGENTS.md': 'A', 'CLAUDE.local.md': 'C'},
        unread=['AGENTS.md'],
    )
    imported = AgentsProject(
        name='imported', files={'AGENTS.md': 'A', 'CLAUDE.md': '@AGENTS.md\n'}, unread=[]
    )
    from_below = AgentsProject(
        name='imported-from-the-claude-directory',
        files={'AGENTS.md': 'A', '.claude/CLAUDE.md': '@../AGENTS.md\n'},
        unread=[],
    )
    only_mentioned = AgentsProject(
        name='import-in-fenced-code',
        files={'AGENTS.md': 'A', 'CLAUDE.md': '```\n@AGENTS.md\n```\n'},
        unread=['AGENTS.md'],
        marks=(pytest.mark.regression,),
    )
    other_agents = AgentsProject(
        name='import-of-another-agents-md',
        files={'AGENTS.md': 'A', 'CLAUDE.md': '@docs/AGENTS.md\n'},
        unread=['AGENTS.md'],
        marks=(pytest.mark.regression,),
    )
    through_others = AgentsProject(
        name='imported-through-other-files',
        files={
            'AGENTS.md': 'A',
            'CLAUDE.md': '@docs/a.md\n',
            'docs/a.md': '@b.md\n',
            'docs/b.md': '@a.md and @../AGENTS.md\n',
        },
        unread=[],
        marks=(pytest.mark.regression,),
    )
    too_deep = AgentsProject(
        name='imported-after-more-than-four-hops',
        files={
            'AGENTS.md': 'A',
            'CLAUDE.md': '@1.md\n',
            '1.md': '@2.md\n',
            '2.md': '@3.md\n',
            '3.md': '@4.md\n',
            '4.md': '@AGENTS.md\n',
        },
        unread=['AGENTS.md'],
    )
    cases = [
        alone,
        unread,
        local,
        imported,
        from_below,
        only_mentioned,
        other_agents,
        through_others,
        too_deep,
    ]
    return pytest.mark.parametrize('project', [case.param for case in cases])


class TestFindUnreadAgentsFiles:
    def list_unread(self, root: Path) -> list[str]:
        unread = find_unread_agents_files(find_instruction_files(root))
        return [entry.name for entry in unread]

    @agents_project_cases()
    def test_an_agents_md_no_claude_md_imports_is_reported(
        self, tmp_path: Path, project: AgentsProject
    ) -> None:
        write_files(tmp_path, project.files)

        assert self.list_unread(tmp_path) == project.unread

    def test_a_symlinked_claude_md_reads_its_target(self, tmp_path: Path) -> None:
        write_files(tmp_path, {'AGENTS.md': 'A'})
        tmp_path.joinpath('CLAUDE.md').symlink_to('AGENTS.md')

        assert self.list_unread(tmp_path) == []
