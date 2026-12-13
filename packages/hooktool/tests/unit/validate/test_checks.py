import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from rygentic_hooktool.errors import NotAnObjectError
from rygentic_hooktool.validate.checks import check_hooks
from rygentic_hooktool.validate.hooks_file import HooksFile
from rygentic_hooktool.validate.nodes import decode_hooks

from packages.hooktool.tests.hooks import command_handler, hooks_on, on_bash

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Finding, Level

    from packages.hooktool.tests.hooks import Entry

SETTINGS = Path('settings.json')
PLUGIN_FILE = Path('hooks.json')


def check(hooks: object, *, path: Path = SETTINGS, **top_level: object) -> list[Finding]:
    config = {'hooks': hooks, **top_level}
    hooks_file = HooksFile(path=path, text=json.dumps(config), config=config)
    return check_hooks(hooks_file, decode_hooks(config))


def http_handler(**fields: object) -> Entry:
    return {'type': 'http', 'url': 'http://localhost:8080/hook', 'timeout': 10, **fields}


@dataclass(slots=True, kw_only=True, frozen=True)
class FlawedHooks:
    name: str
    hooks: Entry
    level: Level
    message: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def flawed_hooks_cases() -> pytest.MarkDecorator:
    no_events = FlawedHooks(
        name='no-events', hooks={}, level='error', message='hooks: must not be an empty object'
    )
    empty_event = FlawedHooks(
        name='empty-event',
        hooks={'PreToolUse': []},
        level='error',
        message='hooks.PreToolUse: must not be an empty array',
    )
    empty_command = FlawedHooks(
        name='empty-command',
        hooks=on_bash(command_handler('  ')),
        level='error',
        message='command must not be empty',
    )
    empty_variable = FlawedHooks(
        name='empty-environment-variable',
        hooks=on_bash(http_handler(allowedEnvVars=['TOKEN', ''])),
        level='error',
        message='allowedEnvVars[1] must be a non-empty string',
    )
    other_scheme = FlawedHooks(
        name='url-with-another-scheme',
        hooks=on_bash(http_handler(url='ftp://example.com/h')),
        level='error',
        message='url must use http:// or https://',
    )
    broken_matcher = FlawedHooks(
        name='matcher-that-is-no-regex',
        hooks=hooks_on('PreToolUse', command_handler('true'), matcher='('),
        level='error',
        message="matcher '(' is not a valid regular expression",
    )
    ignored_matcher = FlawedHooks(
        name='matcher-on-an-event-without-one',
        hooks=hooks_on('Stop', command_handler('true'), matcher='Bash'),
        level='warning',
        message='matcher is ignored on Stop',
    )
    every_call = FlawedHooks(
        name='tool-event-without-a-matcher',
        hooks=hooks_on('PreToolUse', command_handler('true')),
        level='warning',
        message='runs on every tool call',
    )
    cases = [
        no_events,
        empty_event,
        empty_command,
        empty_variable,
        other_scheme,
        broken_matcher,
        ignored_matcher,
        every_call,
    ]
    return pytest.mark.parametrize('flawed', [case.param for case in cases])


def flawed_timeout_cases() -> pytest.MarkDecorator:
    usual = FlawedHooks(
        name='usual-default',
        hooks=on_bash({'type': 'command', 'command': 'true'}),
        level='warning',
        message='default of 600 s',
    )
    lowered = FlawedHooks(
        name='default-of-the-event',
        hooks=hooks_on('UserPromptSubmit', {'type': 'command', 'command': 'true'}),
        level='warning',
        message='default of 30 s',
    )
    mcp_tool = FlawedHooks(
        name='mcp-tool',
        hooks=hooks_on('SessionEnd', {'type': 'mcp_tool', 'server': 's', 'tool': 't'}),
        level='warning',
        message='default of 1.5 s',
    )
    waking = FlawedHooks(
        name='background-hook-that-wakes-claude',
        hooks=on_bash({'type': 'command', 'command': 'true', 'asyncRewake': True}),
        level='warning',
        message='default of 600 s',
        marks=(pytest.mark.regression,),
    )
    interrupt = FlawedHooks(
        name='event-that-ignores-async',
        hooks=hooks_on('Interrupt', {'type': 'command', 'command': 'true', 'async': True}),
        level='warning',
        message='default of 30 s',
        marks=(pytest.mark.regression,),
    )
    slow = FlawedHooks(
        name='slow-policy-check',
        hooks=on_bash(command_handler('true', timeout=60)),
        level='warning',
        message='timeout is 60 s on PreToolUse',
    )
    return pytest.mark.parametrize(
        'flawed',
        [usual.param, lowered.param, mcp_tool.param, waking.param, interrupt.param, slow.param],
    )


def sound_hooks_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'hooks',
        [
            pytest.param(on_bash(http_handler(headers={'A': '$T'})), id='http'),
            pytest.param(hooks_on('Stop', command_handler('true')), id='event-without-matcher'),
            pytest.param(
                on_bash({'type': 'command', 'command': 'true', 'async': True}),
                id='background-without-timeout',
            ),
            pytest.param(
                on_bash(command_handler('true', timeout=60, asyncRewake=True)),
                id='slow-in-the-background',
            ),
            pytest.param(
                on_bash(command_handler('true', timeout=60, onFailure='block')),
                id='slow-check-that-blocks-on-timeout',
            ),
            pytest.param(
                hooks_on('PostToolUse', command_handler('true', timeout=60), matcher='Bash'),
                id='slow-outside-enforcement',
            ),
            pytest.param(on_bash({'type': 'prompt', 'prompt': 'p'}), id='prompt-without-timeout'),
        ],
    )


class TestCheckHooks:
    def assert_only_finding(self, flawed: FlawedHooks) -> None:
        findings = check(flawed.hooks)

        assert [found.level for found in findings] == [flawed.level]
        assert flawed.message in findings[0].message

    @sound_hooks_cases()
    def test_sound_hooks_have_no_findings(self, hooks: Entry) -> None:
        assert check(hooks) == []

    @flawed_hooks_cases()
    def test_a_flaw_is_one_finding(self, flawed: FlawedHooks) -> None:
        self.assert_only_finding(flawed)

    @flawed_timeout_cases()
    def test_a_doubtful_timeout_is_one_finding(self, flawed: FlawedHooks) -> None:
        self.assert_only_finding(flawed)

    def test_a_part_the_schema_rejected_is_not_checked_again(self) -> None:
        assert check(on_bash({'type': 'command', 'command': '', 'bogus': 1})) == []


class TestTopLevel:
    hooks = on_bash(command_handler('true'))

    def test_a_plugin_file_holds_only_hooks_and_a_description(self) -> None:
        findings = check(self.hooks, path=PLUGIN_FILE, description='Formats', version=1)

        assert ["'version'" in found.message for found in findings] == [True]

    def test_a_settings_file_may_hold_other_settings(self) -> None:
        assert check(self.hooks, permissions={'allow': []}) == []


class TestFileThatIsNotAnObject:
    broken = HooksFile(path=PLUGIN_FILE, text='{"hooks": ', config=None)

    def test_claude_s_own_error_is_enough(self) -> None:
        assert check_hooks(self.broken, decode_hooks(None), builtin_errored=True) == []

    def test_without_an_error_from_claude_there_is_no_verdict(self) -> None:
        with pytest.raises(NotAnObjectError):
            check_hooks(self.broken, decode_hooks(None))
