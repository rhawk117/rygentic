from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_core.files import write_files
from rygentic_core.findings import error
from rygentic_hooktool.validate.hooks_file import read_hooks_file
from rygentic_hooktool.validate.schema import CommandHook
from rygentic_hooktool.validate.scripts import check_scripts

from packages.hooktool.tests.hooks import command_handler

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Finding, Level

    from packages.hooktool.tests.hooks import Entry, HookRoot

PLUGIN = '${CLAUDE_PLUGIN_ROOT}/hooks/scripts'


@dataclass(slots=True, kw_only=True, frozen=True)
class ScriptUse:
    name: str
    handler: Entry
    level: Level
    message: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def wrong_script_cases() -> pytest.MarkDecorator:
    shell_form = ScriptUse(
        name='shell-form',
        handler=command_handler(f'python3 "{PLUGIN}/missing.py"'),
        level='error',
        message='script not found at',
    )
    exec_form = ScriptUse(
        name='exec-form',
        handler=command_handler('python3', args=[f'{PLUGIN}/missing.py']),
        level='error',
        message='script not found at',
    )
    node = ScriptUse(
        name='node-script',
        handler=command_handler(f'node {PLUGIN}/missing.mjs'),
        level='error',
        message='script not found at',
    )
    directory = ScriptUse(
        name='directory',
        handler=command_handler(f'python3 "{PLUGIN}/package.py"'),
        level='error',
        message='script path is not a file',
    )
    absolute = ScriptUse(
        name='absolute-path',
        handler=command_handler('python3 /opt/none/x.py'),
        level='warning',
        message='absolute script path /opt/none/x.py does not exist',
    )
    cases = [shell_form, exec_form, node, directory, absolute]
    return pytest.mark.parametrize('use', [case.param for case in cases])


def accepted_command_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'handler',
        [
            pytest.param(command_handler(f'python3 {PLUGIN}/check.py --fix'), id='with-a-flag'),
            pytest.param(command_handler('python3', args=[f'{PLUGIN}/check.py']), id='exec-form'),
            pytest.param(command_handler('python3 scripts/missing.py'), id='relative-path'),
            pytest.param(command_handler('python3 ~/missing.py'), id='home-path'),
            pytest.param(command_handler('python3 "$HOME/missing.py"'), id='other-variable'),
            pytest.param(
                command_handler('"${CLAUDE_PROJECT_DIR}/missing.py"'), id='project-of-a-plugin'
            ),
        ],
    )


def find_script_problems(path: Path, handler: Entry) -> list[Finding]:
    hook = msgspec.convert(handler, CommandHook)
    return check_scripts('hook', hook, read_hooks_file(path))


@pytest.fixture
def plugin_file(hook_root: HookRoot) -> Path:
    write_files(hook_root.root, {'hooks/scripts/package.py/__init__.py': ''})
    return hook_root.write_plugin({})


@pytest.fixture
def settings_file(hook_root: HookRoot) -> Path:
    return hook_root.write_settings({})


class TestCheckScripts:
    gate = command_handler('"${CLAUDE_PROJECT_DIR}"/.claude/hooks/gate.py')

    @wrong_script_cases()
    def test_a_script_that_is_not_there_is_reported(
        self, plugin_file: Path, use: ScriptUse
    ) -> None:
        findings = find_script_problems(plugin_file, use.handler)

        assert [found.level for found in findings] == [use.level]
        assert use.message in findings[0].message

    @accepted_command_cases()
    def test_a_script_that_exists_or_cannot_be_located_is_not(
        self, plugin_file: Path, handler: Entry
    ) -> None:
        assert find_script_problems(plugin_file, handler) == []

    def test_a_settings_file_names_scripts_of_its_project(
        self, hook_root: HookRoot, settings_file: Path
    ) -> None:
        gate = hook_root.root.joinpath('.claude', 'hooks', 'gate.py')
        before = find_script_problems(settings_file, self.gate)
        write_files(hook_root.root, {'.claude/hooks/gate.py': ''})

        assert before == [error(f'hook: script not found at {gate}')]
        assert find_script_problems(settings_file, self.gate) == []
