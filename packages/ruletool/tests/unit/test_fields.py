from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_core.frontmatter import parse_markdown
from rygentic_ruletool.fields import check_frontmatter, list_patterns

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Finding

PATTERNS = st.lists(st.from_regex(r'[a-z]+/\*\.(ts|\{ts,tsx\})', fullmatch=True), min_size=1)


@given(patterns=PATTERNS)
def test_a_list_and_a_comma_separated_string_are_the_same(patterns: list[str]) -> None:
    assert list_patterns(', '.join(patterns)) == list_patterns(patterns) == patterns


def check(frontmatter: str) -> list[Finding]:
    return check_frontmatter(parse_markdown(f'---\n{frontmatter}\n---\nText.\n'))


@dataclass(slots=True, kw_only=True, frozen=True)
class BrokenFrontmatter:
    name: str
    text: str
    message: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def broken_frontmatter_cases() -> pytest.MarkDecorator:
    not_yaml = BrokenFrontmatter(
        name='not-yaml',
        text='paths: "src/**"\nthis is not a pair',
        message='loads the rule as if it had no paths',
    )
    no_value = BrokenFrontmatter(name='no-value', text='paths:', message='paths is empty')
    blank = BrokenFrontmatter(name='blank-patterns', text='paths: " , "', message='paths is empty')
    date = BrokenFrontmatter(name='date', text='paths: 2024-01-01', message='got `date`')
    boolean = BrokenFrontmatter(name='boolean', text='paths: true', message='got `bool`')
    number_key = BrokenFrontmatter(
        name='key-that-is-no-string', text='1: one', message='keys must be strings'
    )
    cases = [not_yaml, no_value, blank, date, boolean, number_key]
    return pytest.mark.parametrize('broken', [case.param for case in cases])


def sound_frontmatter_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('paths: ["src/**/*.ts", "lib/**/*.ts"]', id='list'),
            pytest.param('paths: "src/**/*.{ts,tsx}, lib/**/*.ts"', id='string'),
            pytest.param('note: hi', id='no-paths'),
            pytest.param('', id='no-fields'),
            pytest.param('applyTo: "**/*.py"\nexcludeAgent: x', id='fields-of-another-host'),
        ],
    )


class TestCheckFrontmatter:
    @sound_frontmatter_cases()
    def test_sound_frontmatter_has_no_findings(self, text: str) -> None:
        assert check(text) == []

    @broken_frontmatter_cases()
    def test_broken_frontmatter_is_one_error(self, broken: BrokenFrontmatter) -> None:
        findings = check(broken.text)

        assert [found.level for found in findings] == ['error']
        assert broken.message in findings[0].message

    def test_a_rule_without_frontmatter_has_no_findings(self) -> None:
        assert check_frontmatter(parse_markdown('# Rule\n')) == []
