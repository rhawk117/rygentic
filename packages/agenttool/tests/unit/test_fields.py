from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_agenttool.fields import KNOWN_KEYS, PLUGIN_IGNORED_KEYS, check_fields

from packages.agenttool.tests.agents import DESCRIPTION

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Finding, Level
    from rygentic_core.frontmatter import Fields


@dataclass(slots=True, kw_only=True, frozen=True)
class FlawedFields:
    name: str
    changes: Fields
    level: Level
    message: str
    plugin: bool = False
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def agent_fields(changes: Fields) -> Fields:
    return {'name': 'demo-agent', 'description': DESCRIPTION, 'tools': 'Read, Grep', **changes}


def check(changes: Fields, *, plugin: bool = False) -> list[Finding]:
    return check_fields(agent_fields(changes), plugin=plugin, builtin_errored=False)


def skipped_file_cases() -> pytest.MarkDecorator:
    no_name = FlawedFields(
        name='no-name',
        changes={'name': None},
        level='error',
        message='name is missing or empty; Claude Code skips',
    )
    blank_name = FlawedFields(
        name='blank-name',
        changes={'name': ' '},
        level='error',
        message='name is missing or empty; Claude Code skips',
    )
    leading_hyphen = FlawedFields(
        name='name-starts-with-a-hyphen',
        changes={'name': '-lead'},
        level='error',
        message='makes Claude Code skip the file',
    )
    scoped = FlawedFields(
        name='name-with-a-colon',
        changes={'name': 'my:agent'},
        level='error',
        message='makes Claude Code skip the file',
    )
    too_long = FlawedFields(
        name='name-one-over-the-limit',
        changes={'name': 'a' * 257},
        level='error',
        message='makes Claude Code skip the file',
    )
    no_description = FlawedFields(
        name='no-description',
        changes={'description': None},
        level='error',
        message='description is missing or empty',
    )
    cases = [no_name, blank_name, leading_hyphen, scoped, too_long, no_description]
    return pytest.mark.parametrize('flawed', [case.param for case in cases])


def doubtful_value_cases() -> pytest.MarkDecorator:
    unusual_name = FlawedFields(
        name='name-that-still-loads',
        changes={'name': 'Demo Agent'},
        level='warning',
        message='is not lowercase letters, digits and single hyphens',
    )
    no_trigger = FlawedFields(
        name='description-without-a-trigger',
        changes={'description': 'Reviews code carefully'},
        level='warning',
        message='no trigger condition',
    )
    inherits = FlawedFields(
        name='no-tools',
        changes={'tools': None},
        level='warning',
        message='inherits every tool',
    )
    unknown_tool = FlawedFields(
        name='unknown-tool',
        changes={'tools': ['Read', 'Reed']},
        level='warning',
        message="'Reed' is not a tool name",
    )
    both_lists = FlawedFields(
        name='tools-and-disallowed-tools',
        changes={'disallowedTools': 'Write'},
        level='warning',
        message="'disallowedTools' is applied first",
    )
    no_budget = FlawedFields(
        name='commands-without-max-turns',
        changes={'tools': 'Read, Bash(git status *)'},
        level='warning',
        message='sets no maxTurns',
    )
    unknown_key = FlawedFields(
        name='unknown-key',
        changes={'infer': False},
        level='warning',
        message="'infer' is not a documented frontmatter key",
    )
    bypass = FlawedFields(
        name='bypass-permissions',
        changes={'permissionMode': 'bypassPermissions'},
        level='warning',
        message="keeps the main conversation's permission mode",
    )
    unnamed_plugin = FlawedFields(
        name='plugin-agent-without-a-name',
        changes={'name': None},
        level='warning',
        message='loads under its filename',
        plugin=True,
    )
    cases = [
        unusual_name,
        no_trigger,
        inherits,
        unknown_tool,
        both_lists,
        no_budget,
        unknown_key,
        bypass,
        unnamed_plugin,
    ]
    return pytest.mark.parametrize('flawed', [case.param for case in cases])


def wrong_model_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'model',
        [
            pytest.param('gpt4', id='other-vendor'),
            pytest.param('Sonnet', id='capitalized-alias'),
            pytest.param('opus[2m]', id='unknown-context-size'),
        ],
    )


def plugin_ignored_key_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'key', [pytest.param(key, id=key) for key in PLUGIN_IGNORED_KEYS]
    )


class TestCheckFields:
    accepted = st.fixed_dictionaries(
        {},
        optional={
            'name': st.from_regex(r'[a-z0-9]{1,9}(-[a-z0-9]{1,9}){0,3}', fullmatch=True),
            'tools': st.sampled_from(('', [], 'Agent(worker, researcher), Read', ['mcp__a__*'])),
            'model': st.sampled_from(('sonnet', 'opus[1m]', 'inherit', 'claude-opus-5-5')),
            'maxTurns': st.integers(min_value=1, max_value=99),
            'autoCompactWindow': st.just(100_000),
            'experimental': st.just({'cacheTtl': '1h'}),
        },
    )

    def assert_only_finding(self, flawed: FlawedFields) -> None:
        findings = check(flawed.changes, plugin=flawed.plugin)

        assert [found.level for found in findings] == [flawed.level]
        assert flawed.message in findings[0].message

    @given(changes=accepted, plugin=st.booleans())
    def test_documented_values_have_no_findings(self, changes: Fields, *, plugin: bool) -> None:
        assert check(changes, plugin=plugin) == []

    @skipped_file_cases()
    def test_a_value_that_makes_claude_skip_the_file_is_an_error(
        self, flawed: FlawedFields
    ) -> None:
        self.assert_only_finding(flawed)

    @doubtful_value_cases()
    def test_a_value_claude_accepts_but_is_rarely_meant_is_a_warning(
        self, flawed: FlawedFields
    ) -> None:
        self.assert_only_finding(flawed)

    @wrong_model_cases()
    def test_a_model_claude_does_not_know_is_an_error(self, model: str) -> None:
        assert [found.level for found in check({'model': model})] == ['error']

    @plugin_ignored_key_cases()
    def test_a_key_plugins_cannot_set_is_a_warning_only_there(self, key: str) -> None:
        changes: Fields = {key: 'acceptEdits'}

        assert check(changes) == []
        assert [found.level for found in check(changes, plugin=True)] == ['warning']

    def test_a_plugin_agent_may_leave_out_its_description(self) -> None:
        assert check({'description': None}, plugin=True) == []

    def test_a_value_of_the_wrong_type_is_one_error(self) -> None:
        findings = check({'name': ['a', 'b']})

        assert [found.level for found in findings] == ['error']
        assert '$.name' in findings[0].message

    @given(key=st.text(min_size=1).filter(lambda key: key not in KNOWN_KEYS))
    def test_any_undocumented_key_is_named(self, key: str) -> None:
        assert [repr(key) in found.message for found in check({key: 1})] == [True]


class TestCheckTools:
    def test_a_budget_lets_an_agent_run_commands(self) -> None:
        assert check({'tools': 'Read, Bash', 'maxTurns': 20}) == []

    def test_a_denylist_alone_only_leaves_the_inherited_tools(self) -> None:
        findings = check({'tools': None, 'disallowedTools': 'Write'})

        assert ['inherits every tool' in found.message for found in findings] == [True]
