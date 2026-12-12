from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_ruletool.audit import SKIPPED_BYTES, TARGET_LINES, audit_files
from rygentic_ruletool.files import AGENTS_MD_NAMES, CLAUDE_MD_NAMES

from packages.ruletool.tests.rules import SOUND_RULE, instruction_file, scoped_to

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


def always_on_name_cases() -> pytest.MarkDecorator:
    names = (*CLAUDE_MD_NAMES, *AGENTS_MD_NAMES)
    return pytest.mark.parametrize('name', [pytest.param(name, id=name) for name in names])


class TestAuditFiles:
    unscoped = '# Python\n\n- Use type hints.\n'
    empty_paths = '---\npaths:\n---\n# Rule\n'

    def list_findings(self, name: str, text: str) -> list[tuple[str, str]]:
        findings = audit_files([instruction_file(name, text)])
        return [(found.level, found.message) for found in findings]

    def test_a_scoped_rule_has_no_findings(self) -> None:
        assert self.list_findings('.claude/rules/a/b.md', SOUND_RULE) == []

    def test_a_rule_that_always_loads_is_info_without_section_checks(self) -> None:
        findings = self.list_findings('.claude/rules/py.md', self.unscoped)

        assert [level for level, _ in findings] == ['info']
        assert findings[0][1].startswith('.claude/rules/py.md: no paths frontmatter')

    def test_a_frontmatter_problem_names_the_rule(self) -> None:
        findings = self.list_findings('.claude/rules/py.md', self.empty_paths)

        assert [level for level, _ in findings] == ['error']
        assert findings[0][1].startswith('.claude/rules/py.md: paths is empty')

    @always_on_name_cases()
    @given(lines=st.integers(min_value=TARGET_LINES - 3, max_value=TARGET_LINES + 3))
    def test_a_file_that_always_loads_stays_under_the_target(self, name: str, lines: int) -> None:
        findings = self.list_findings(name, '- a rule\n' * lines)

        expected = [f'{name}: {lines} lines, at or over the'] if lines >= TARGET_LINES else []
        assert [message.partition(' 200-line')[0] for _, message in findings] == expected

    def test_a_scoped_rule_is_not_held_to_the_target(self) -> None:
        text = f'{SOUND_RULE}{"filler\n" * TARGET_LINES}'

        assert self.list_findings('.claude/rules/big.md', text) == []

    @pytest.mark.regression
    def test_a_rule_that_always_loads_is_held_to_the_target(self) -> None:
        findings = self.list_findings('.claude/rules/big.md', 'filler\n' * TARGET_LINES)

        assert [level for level, _ in findings] == ['info', 'warning']

    def test_a_file_claude_skips_is_an_error(self) -> None:
        at_limit = self.list_findings('CLAUDE.md', 'x' * SKIPPED_BYTES)
        over_limit = self.list_findings('CLAUDE.md', 'x' * (SKIPPED_BYTES + 1))

        assert at_limit == []
        assert over_limit == [
            ('error', 'CLAUDE.md: over 4 MiB, so Claude Code skips the file entirely')
        ]

    def test_an_import_is_info(self) -> None:
        findings = self.list_findings('CLAUDE.md', '@docs/extra.md\n')

        assert [level for level, _ in findings] == ['info']
        assert findings[0][1].startswith('CLAUDE.md:1: `@docs/extra.md` expands at launch')


@dataclass(slots=True, kw_only=True, frozen=True)
class CompetingFile:
    name: str
    path: str
    text: str
    conflicts: bool
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def competing_file_cases() -> pytest.MarkDecorator:
    command = 'Run `make test`.\n'
    local = CompetingFile(name='claude-md', path='CLAUDE.local.md', text=command, conflicts=True)
    unscoped = CompetingFile(
        name='rule-that-always-loads',
        path='.claude/rules/a.md',
        text=command,
        conflicts=True,
        marks=(pytest.mark.regression,),
    )
    scoped = CompetingFile(
        name='scoped-rule',
        path='.claude/rules/a.md',
        text=f'{scoped_to("src/**")}{command}',
        conflicts=False,
    )
    unread = CompetingFile(
        name='agents-md-claude-does-not-read',
        path='AGENTS.md',
        text=command,
        conflicts=False,
        marks=(pytest.mark.regression,),
    )
    return pytest.mark.parametrize(
        'competing', [local.param, unscoped.param, scoped.param, unread.param]
    )


class TestCompetingCommands:
    claude_md = instruction_file('CLAUDE.md', 'Run `npm test`.\n')

    @competing_file_cases()
    def test_only_files_that_always_load_compete(self, competing: CompetingFile) -> None:
        other = instruction_file(competing.path, competing.text)
        findings = audit_files([self.claude_md, other])

        found = any('multiple test commands' in finding.message for finding in findings)
        assert found is competing.conflicts
