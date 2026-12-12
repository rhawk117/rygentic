import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_hooktool.contract.expectations import (
    Expectations,
    check_contract,
    parse_field_expectation,
)
from rygentic_hooktool.contract.launch import HookRun
from rygentic_hooktool.events import EVENT_NAMES, EXIT_2_IGNORED_EVENTS, PLAIN_TEXT_EVENTS

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

EVENTS = st.sampled_from(sorted(EVENT_NAMES))
BLOCKABLE_EVENTS = st.sampled_from(sorted(EVENT_NAMES - EXIT_2_IGNORED_EVENTS))


def is_unknown_event(name: str) -> bool:
    return name not in EVENT_NAMES


def hook_run(stdout: str = '', *, exit_code: int = 0, stderr: str = '') -> HookRun:
    return HookRun(exit_code=exit_code, stdout=stdout, stderr=stderr)


@dataclass(slots=True, kw_only=True, frozen=True)
class FieldCheck:
    name: str
    spec: str
    problems: tuple[str, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def field_check_cases() -> pytest.MarkDecorator:
    present = FieldCheck(name='present', spec='hookSpecificOutput')
    text = FieldCheck(name='text-value', spec='hookSpecificOutput.s=a')
    number = FieldCheck(name='number-value', spec='hookSpecificOutput.n=3')
    boolean = FieldCheck(name='boolean-value', spec='continue=false')
    other = FieldCheck(
        name='other-value',
        spec='hookSpecificOutput.s=b',
        problems=('hookSpecificOutput.s="a", expected b',),
    )
    missing = FieldCheck(name='missing', spec='reason', problems=('missing field reason',))
    below_a_value = FieldCheck(
        name='key-below-a-plain-value', spec='continue.x', problems=('missing field continue.x',)
    )
    cases = [present, text, number, boolean, other, missing, below_a_value]
    return pytest.mark.parametrize('field_check', [case.param for case in cases])


class TestCheckContract:
    blocking = Expectations(exit_code=2)
    output = json.dumps({'continue': False, 'hookSpecificOutput': {'n': 3, 's': 'a'}})

    @field_check_cases()
    def test_an_expected_field_is_looked_up_by_its_dotted_key(
        self, field_check: FieldCheck
    ) -> None:
        expectations = Expectations(fields=(parse_field_expectation(field_check.spec),))
        findings = check_contract(hook_run(self.output), expectations, 'PreToolUse')

        assert tuple(found.message for found in findings) == field_check.problems

    @given(event=EVENTS)
    def test_exit_two_passes_only_where_claude_reads_it(self, event: str) -> None:
        findings = check_contract(hook_run(exit_code=2), self.blocking, event)

        assert (findings == []) is (event not in EXIT_2_IGNORED_EVENTS)

    @given(event=EVENTS)
    def test_plain_text_passes_only_where_claude_reads_it(self, event: str) -> None:
        findings = check_contract(hook_run('Branch: main'), Expectations(), event)

        assert (findings == []) is (event in PLAIN_TEXT_EVENTS)

    @pytest.mark.regression
    @given(event=BLOCKABLE_EVENTS)
    @example(event='PreToolUse').via('plain text failed a hook that blocks with exit 2')
    def test_plain_text_is_no_error_when_the_hook_blocks(self, event: str) -> None:
        run = hook_run('blocked by policy', exit_code=2, stderr='reason')

        assert check_contract(run, self.blocking, event) == []

    @pytest.mark.regression
    @given(event=st.none() | st.text().filter(is_unknown_event))
    @example(event=None).via('plain text failed for a payload that names no event')
    def test_without_a_known_event_its_rules_are_not_applied(self, event: str | None) -> None:
        findings = check_contract(hook_run('Branch: main'), Expectations(), event)

        assert [found.level for found in findings] == ['warning']
        assert 'hook_event_name' in findings[0].message

    @given(event=EVENTS)
    def test_a_broken_object_fails_on_every_event(self, event: str) -> None:
        findings = check_contract(hook_run('{not json}'), Expectations(), event)

        assert ['not one JSON object' in found.message for found in findings] == [True]

    @given(exit_code=st.integers(min_value=3, max_value=255) | st.just(1))
    def test_another_exit_code_is_explained_with_its_stderr(self, exit_code: int) -> None:
        run = hook_run(exit_code=exit_code, stderr='no such file')
        findings = check_contract(run, Expectations(), 'PreToolUse')

        assert len(findings) == 1
        assert f'exit {exit_code}, expected 0' in findings[0].message
        assert 'only exit 2 blocks' in findings[0].message
        assert findings[0].message.endswith('stderr: no such file')

    def test_output_is_an_error_when_silence_was_expected(self) -> None:
        silent = Expectations(silent=True)

        assert check_contract(hook_run(), silent, 'PreToolUse') == []
        assert len(check_contract(hook_run(self.output), silent, 'PreToolUse')) == 1
