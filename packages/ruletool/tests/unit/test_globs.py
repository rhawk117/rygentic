from dataclasses import dataclass
from math import prod
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_ruletool.globs import check_patterns, count_expanded, split_outside_braces

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Level

NAMES = st.text('abc*./', min_size=1, max_size=4)
GROUPS = st.lists(st.lists(NAMES, min_size=2, max_size=4), max_size=4)


def write_group(names: list[str]) -> str:
    return f'{{{",".join(names)}}}'


@given(groups=GROUPS)
def test_the_groups_of_a_pattern_multiply(groups: list[list[str]]) -> None:
    pattern = '/'.join(map(write_group, groups))

    assert count_expanded(pattern) == prod(map(len, groups))


@given(groups=GROUPS)
def test_a_nested_group_adds_its_alternatives(groups: list[list[str]]) -> None:
    pattern = write_group(['x', *map(write_group, groups)])

    assert count_expanded(pattern) == 1 + sum(map(len, groups))


@given(text=st.text('ab,}\\'))
def test_a_brace_that_is_never_closed_is_literal(text: str) -> None:
    assert count_expanded(text.replace('}', '{')) == 1


@given(groups=GROUPS)
def test_a_comma_splits_only_outside_braces(groups: list[list[str]]) -> None:
    patterns = list(map(write_group, groups)) or ['']

    assert split_outside_braces(','.join(patterns)) == patterns


@dataclass(slots=True, kw_only=True, frozen=True)
class FlawedPatterns:
    name: str
    patterns: tuple[str, ...]
    message: str
    level: Level = 'warning'
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def flawed_patterns_cases() -> pytest.MarkDecorator:
    five = '{a,b,c,d,e}'
    everything = FlawedPatterns(
        name='every-file', patterns=('**',), message="'**' matches every file"
    )
    every_path = FlawedPatterns(
        name='every-path', patterns=('**/*',), message="'**/*' matches every file"
    )
    open_bracket = FlawedPatterns(
        name='open-bracket', patterns=('photos [2024/**',), message="'photos [2024/**' has a '['"
    )
    one_pattern = FlawedPatterns(
        name='one-pattern-over-budget',
        patterns=(f'{"/".join([five] * 5)}/*.{{ts,tsx}}',),
        message='expands to 6250 patterns, over the budget of 1000',
        level='error',
    )
    together = FlawedPatterns(
        name='list-over-budget',
        patterns=(f'{"/".join([five] * 4)}/*.ts',) * 2,
        message='expands to 1250 patterns, over the budget of 1000',
        level='error',
    )
    cases = [everything, every_path, open_bracket, one_pattern, together]
    return pytest.mark.parametrize('flawed', [case.param for case in cases])


def sound_pattern_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'pattern',
        [
            pytest.param('src/**/*.{ts,tsx}', id='braces'),
            pytest.param('/'.join(['{a,b,c,d,e,f,g,h,i,j}'] * 3), id='exactly-the-budget'),
            pytest.param('*.py', id='name-at-any-depth', marks=pytest.mark.regression),
            pytest.param('/*.py', id='name-at-the-root-only', marks=pytest.mark.regression),
            pytest.param('src/[abc]/*.py', id='bracket-set'),
            pytest.param('src/[!a]/*.py', id='negated-set'),
            pytest.param('src/[]a]/*.py', id='set-that-holds-a-bracket'),
            pytest.param(r'photos \[2024/**', id='escaped-bracket'),
        ],
    )


class TestCheckPatterns:
    @sound_pattern_cases()
    def test_a_sound_pattern_has_no_findings(self, pattern: str) -> None:
        assert check_patterns([pattern]) == []

    @flawed_patterns_cases()
    def test_a_flaw_is_one_finding(self, flawed: FlawedPatterns) -> None:
        findings = check_patterns(flawed.patterns)

        assert [found.level for found in findings] == [flawed.level]
        assert flawed.message in findings[0].message
