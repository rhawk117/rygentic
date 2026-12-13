from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_ruletool.lines import REFERENCE_CUES, check_lines

from packages.ruletool.tests.rules import instruction_file

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


@dataclass(slots=True, kw_only=True, frozen=True)
class LintLeak:
    name: str
    line: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def lint_leak_cases() -> pytest.MarkDecorator:
    leaks = [
        LintLeak(name='indentation', line='- Indentation: 2 spaces'),
        LintLeak(name='line length', line='- Line Length: at most 80'),
        LintLeak(name='naming case', line='- Use snake_case names.'),
        LintLeak(name='import ordering', line='- Organize imports.'),
        LintLeak(name='quote style', line='- Prefer single quotes.'),
        LintLeak(name='semicolons', line='- End with semicolons.'),
        LintLeak(name='trailing whitespace', line='- No trailing whitespace.'),
        LintLeak(name='formatter settings', line='- Follow the prettier config.'),
    ]
    return pytest.mark.parametrize('leak', [leak.param for leak in leaks])


class TestCheckLines:
    blind = 'See `docs/plugin-reorg.md`.'
    blind_link = 'See [the plan](docs/plan.md).'

    def list_messages(self, line: str) -> list[str]:
        findings = check_lines(instruction_file('CLAUDE.md', f'# P\n\n{line}\n'))
        return [found.message for found in findings]

    @lint_leak_cases()
    def test_a_convention_a_linter_enforces_is_named(self, leak: LintLeak) -> None:
        assert self.list_messages(leak.line) == [
            (
                f'CLAUDE.md:3: mentions {leak.name}, which a formatter or linter enforces '
                'deterministically'
            )
        ]

    def test_a_reference_that_says_nothing_is_a_warning(self) -> None:
        reason = 'without saying what it contains or when to read it'

        assert self.list_messages(self.blind) == [
            f'CLAUDE.md:3: references `docs/plugin-reorg.md` {reason}'
        ]
        assert self.list_messages(self.blind_link) == [
            f'CLAUDE.md:3: references `docs/plan.md` {reason}'
        ]

    @given(cue=st.sampled_from(REFERENCE_CUES))
    def test_a_reference_that_explains_itself_is_not(self, cue: str) -> None:
        assert self.list_messages(f'{self.blind} {cue.upper()} something') == []

    @given(fence=st.sampled_from(('```', '~~~~')))
    def test_fenced_code_is_not_checked(self, fence: str) -> None:
        assert self.list_messages(f'{fence}md\n{self.blind}\n{fence}') == []

    def test_one_line_can_have_both_problems(self) -> None:
        entry = instruction_file('x.md', f'{self.blind} Use snake_case.')

        assert [found.level for found in check_lines(entry)] == ['warning', 'warning']
