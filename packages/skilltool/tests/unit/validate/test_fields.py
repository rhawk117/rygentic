from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_core.findings import error
from rygentic_core.frontmatter import parse_markdown
from rygentic_skilltool.validate.fields import NAME_MAX, NAME_PATTERN, check_fields

from packages.skilltool.tests.skills import CLEAN_FRONTMATTER, DESCRIPTION

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Finding, Level

CLAUDE_CODE_KEYS = (
    'argument-hint: "[file]"\n'
    'disable-model-invocation: false\n'
    'user-invocable: true\n'
    'when_to_use: Use for files.\n'
    'arguments: file\n'
    'paths: "**/*.md"\n'
    'shell: bash\n'
    'context: fork\n'
    'agent: Explore\n'
    'background: false\n'
    'hooks: {}\n'
    'effort: low\n'
    'model: inherit\n'
    'disallowed-tools: Bash\n'
)


def check_yaml(frontmatter: str, *, directory_name: str = 'demo-skill') -> list[Finding]:
    parsed = parse_markdown(f'---\n{frontmatter}---\nbody\n')
    assert parsed.fields is not None
    return check_fields(parsed.fields, directory_name, builtin_errored=False)


@dataclass(slots=True, kw_only=True, frozen=True)
class FieldProblem:
    name: str
    frontmatter: str
    message: str
    level: Level = 'error'
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def name_problem_cases() -> pytest.MarkDecorator:
    missing = FieldProblem(
        name='missing',
        frontmatter=f'description: {DESCRIPTION}\n',
        message='name is missing',
        level='warning',
    )
    empty = FieldProblem(
        name='empty',
        frontmatter=f'name: ""\ndescription: {DESCRIPTION}\n',
        message='name must not be empty',
    )
    bad_characters = FieldProblem(
        name='bad-characters',
        frontmatter=f'name: Demo_Skill\ndescription: {DESCRIPTION}\n',
        message="name 'Demo_Skill' must be 1 to 64 chars",
    )
    too_long = FieldProblem(
        name='one-over-limit',
        frontmatter=f'name: {"n" * 65}\ndescription: {DESCRIPTION}\n',
        message='must be 1 to 64 chars',
    )
    other_directory = FieldProblem(
        name='differs-from-directory',
        frontmatter=f'name: other-skill\ndescription: {DESCRIPTION}\n',
        message="name 'other-skill' must equal the directory name 'demo-skill'",
    )
    problems = (missing, empty, bad_characters, too_long, other_directory)
    return pytest.mark.parametrize('problem', [problem.param for problem in problems])


def description_problem_cases() -> pytest.MarkDecorator:
    empty = FieldProblem(
        name='empty',
        frontmatter='name: demo-skill\ndescription: ""\n',
        message='description must not be empty',
    )
    too_long = FieldProblem(
        name='one-over-limit',
        frontmatter=f'name: demo-skill\ndescription: {"x" * 1025}\n',
        message='description is 1025 chars; the limit is 1024',
    )
    long_listing = FieldProblem(
        name='listing-over-limit',
        frontmatter=f'{CLEAN_FRONTMATTER}when_to_use: {"y" * 1500}\n',
        message='Claude Code truncates the skill listing at 1536',
        level='warning',
    )
    return pytest.mark.parametrize('problem', [empty.param, too_long.param, long_listing.param])


def optional_field_problem_cases() -> pytest.MarkDecorator:
    texts = (
        ('license-list', 'license: [MIT]', 'got `array` - at `$.license`'),
        ('license-empty', 'license: ""', 'license must not be empty'),
        ('compatibility-number', 'compatibility: 3', 'got `int` - at `$.compatibility`'),
        ('compatibility-empty', 'compatibility: ""', 'compatibility must not be empty'),
        (
            'compatibility-one-over-limit',
            f'compatibility: {"c" * 501}',
            'compatibility is 501 chars; the limit is 500',
        ),
        ('argument-hint-list', 'argument-hint: [file]', 'got `array` - at `$.argument-hint`'),
        ('argument-hint-empty', 'argument-hint: ""', 'argument-hint must not be empty'),
        ('metadata-number', 'metadata:\n  version: 2', 'got `int` - at `$.metadata[...]`'),
        ('unknown-key', 'colour: red', "unknown frontmatter field 'colour'"),
    )
    problems = (
        FieldProblem(name=name, frontmatter=f'{CLEAN_FRONTMATTER}{extra}\n', message=message)
        for name, extra, message in texts
    )
    return pytest.mark.parametrize('problem', [problem.param for problem in problems])


class TestFieldProblems:
    def assert_reported(self, problem: FieldProblem) -> None:
        findings = check_yaml(problem.frontmatter)
        levels = [finding.level for finding in findings if problem.message in finding.message]

        assert levels == [problem.level], findings

    @name_problem_cases()
    def test_a_name_that_cannot_be_used_is_reported(self, problem: FieldProblem) -> None:
        self.assert_reported(problem)

    @description_problem_cases()
    def test_a_description_outside_its_limits_is_reported(self, problem: FieldProblem) -> None:
        self.assert_reported(problem)

    @optional_field_problem_cases()
    def test_an_optional_field_with_a_bad_value_is_reported(self, problem: FieldProblem) -> None:
        self.assert_reported(problem)


class TestAcceptedFields:
    other_hosts = 'handoffs: []\nmcp-servers: {}\ntarget: vscode\n'
    valid_names = st.from_regex(NAME_PATTERN, fullmatch=True).map(
        lambda name: name[:NAME_MAX].strip('-')
    )

    @given(name=valid_names)
    def test_a_valid_name_equal_to_its_directory_has_no_findings(self, name: str) -> None:
        frontmatter = f'name: "{name}"\ndescription: {DESCRIPTION}\n'

        assert check_yaml(frontmatter, directory_name=name) == []

    def test_every_claude_code_key_is_known(self) -> None:
        assert check_yaml(f'{CLEAN_FRONTMATTER}{CLAUDE_CODE_KEYS}') == []

    def test_keys_of_other_agent_hosts_are_unknown(self) -> None:
        assert len(check_yaml(f'{CLEAN_FRONTMATTER}{self.other_hosts}')) == 3


class TestInvocationFlags:
    on_words = st.sampled_from(('true', 'yes', 'on', 'On', 'YES', '1'))
    off_words = st.sampled_from(('false', 'no', 'off', 'Off', 'NO', '0'))

    def check_flags(self, *, disabled: str, invocable: str, hint: str = 'file') -> list[Finding]:
        return check_yaml(
            f'{CLEAN_FRONTMATTER}argument-hint: "{hint}"\n'
            f'disable-model-invocation: {disabled}\nuser-invocable: {invocable}\n'
        )

    @given(disabled=on_words | off_words, invocable=on_words)
    def test_a_skill_the_user_can_invoke_accepts_every_boolean_word(
        self, disabled: str, invocable: str
    ) -> None:
        assert self.check_flags(disabled=disabled, invocable=invocable) == []

    @given(disabled=on_words, invocable=off_words)
    def test_a_skill_nobody_can_invoke_is_an_error(self, disabled: str, invocable: str) -> None:
        findings = self.check_flags(disabled=disabled, invocable=invocable)

        assert [finding.level for finding in findings] == ['error']
        assert 'neither user-invocable nor model-invocable' in findings[0].message

    def test_a_word_that_is_not_a_boolean_is_an_error_for_each_flag(self) -> None:
        findings = self.check_flags(disabled='maybe', invocable='maybe')

        assert [finding.level for finding in findings] == ['error', 'error']

    def test_a_flag_of_the_wrong_type_shows_the_decoder_message(self) -> None:
        assert self.check_flags(disabled='false', invocable='[x]') == [
            error('Expected `bool | int | str`, got `array` - at `$.user-invocable`')
        ]

    def test_a_human_only_skill_without_an_argument_hint_is_a_warning(self) -> None:
        findings = check_yaml(f'{CLEAN_FRONTMATTER}disable-model-invocation: true\n')

        assert [finding.level for finding in findings] == ['warning']
        assert 'human-only skill has no argument-hint' in findings[0].message
