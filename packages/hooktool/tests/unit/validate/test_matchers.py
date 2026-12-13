import re

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_hooktool.validate.matchers import find_regex_problem


def accepted_matcher_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'matcher',
        [
            pytest.param('*', id='star'),
            pytest.param('', id='empty'),
            pytest.param('^Notebook', id='anchored'),
            pytest.param('mcp__memory__.*', id='mcp-server'),
            pytest.param(r'(?<tool>Bash|Edit)\k<tool>', id='javascript-named-group'),
            pytest.param('[^]', id='javascript-any-character'),
            pytest.param('[]', id='javascript-no-character'),
            pytest.param('(?<=Notebook)Edit', id='look-behind'),
            pytest.param(r'\p{L}+', id='unicode-property'),
            pytest.param(r'\cJ', id='control-escape'),
            pytest.param(r'(a)\2', id='reference-to-no-group'),
        ],
    )


def broken_matcher_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'matcher',
        [
            pytest.param('(', id='open-group'),
            pytest.param('*a', id='nothing-to-repeat'),
            pytest.param('[a', id='open-set'),
            pytest.param('a{2,1}', id='reversed-range'),
        ],
    )


@accepted_matcher_cases()
def test_a_matcher_javascript_reads_is_accepted(matcher: str) -> None:
    assert find_regex_problem(matcher, 'PreToolUse') is None


@broken_matcher_cases()
def test_a_matcher_no_engine_reads_is_a_problem(matcher: str) -> None:
    assert find_regex_problem(matcher, 'PreToolUse') is not None


@given(names=st.lists(st.from_regex(r'[A-Za-z0-9_-]+', fullmatch=True), min_size=1))
def test_a_list_of_names_is_never_read_as_a_regex(names: list[str]) -> None:
    assert find_regex_problem('|'.join(names), 'PreToolUse') is None
    assert find_regex_problem(', '.join(names), 'PreToolUse') is None


@given(text=st.text())
def test_escaped_text_is_always_a_valid_matcher(text: str) -> None:
    assert find_regex_problem(re.escape(text), 'StopFailure') is None
