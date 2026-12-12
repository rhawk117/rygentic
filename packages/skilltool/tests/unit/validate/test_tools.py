from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.validate.tools import check_tool_list, check_tool_string, split_tool_string

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Level

RULES = st.from_regex(r'[A-Z][a-z]{1,5}(\([a-z ,*:]{1,9}\))?', fullmatch=True)


@dataclass(slots=True, kw_only=True, frozen=True)
class ToolProblem:
    name: str
    value: str
    message: str
    level: Level = 'error'
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def tool_problem_cases() -> pytest.MarkDecorator:
    empty = ToolProblem(name='empty', value='', message='must not be an empty string')
    empty_entry = ToolProblem(
        name='empty-entry', value='Read,, Grep', message='contains an empty entry'
    )
    unclosed = ToolProblem(
        name='unclosed-rule',
        value='Read Bash(git add *',
        message="entry 'Bash(git add *' is not a Claude Code rule",
    )
    star = ToolProblem(
        name='star-and-others',
        value='* Read',
        message="contains '*' plus other entries",
        level='warning',
    )
    return pytest.mark.parametrize(
        'problem', [empty.param, empty_entry.param, unclosed.param, star.param]
    )


class TestToolString:
    separators = st.sampled_from((' ', ',', ', ', '  '))

    @given(rules=st.lists(RULES, min_size=1), separator=separators)
    def test_rules_are_split_only_outside_parentheses(
        self, rules: list[str], separator: str
    ) -> None:
        text = separator.join(rules)

        assert split_tool_string(text) == rules
        assert check_tool_string(text) == []

    @tool_problem_cases()
    def test_a_bad_value_is_one_finding(self, problem: ToolProblem) -> None:
        findings = check_tool_string(problem.value)

        assert [finding.level for finding in findings] == [problem.level]
        assert problem.message in findings[0].message


class TestToolList:
    @given(rules=st.lists(RULES, min_size=1))
    def test_a_list_of_rules_has_no_findings(self, rules: list[str]) -> None:
        assert check_tool_list(rules) == []

    def test_an_empty_list_is_an_error(self) -> None:
        assert [finding.level for finding in check_tool_list([])] == ['error']
