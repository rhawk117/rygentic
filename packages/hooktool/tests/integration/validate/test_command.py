import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.errors import UnreadableReportError
from rygentic_core.files import MANIFEST_PATH
from rygentic_core.findings import error, warning
from rygentic_hooktool.main import main

from packages.hooktool.tests.fakes import FakeValidator
from packages.hooktool.tests.hooks import command_handler, hooks_on, on_bash

if TYPE_CHECKING:
    from pathlib import Path

    from packages.hooktool.tests.hooks import HookRoot

SOUND = on_bash(command_handler())


def unusable_settings_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('{"hooks": ', id='not-json'),
            pytest.param('[]', id='not-an-object'),
            pytest.param('{"model": "x"}', id='no-hooks-key'),
        ],
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateCli:
    capsys: pytest.CaptureFixture[str]

    def run(
        self, path: Path, *options: str, validator: FakeValidator | None = None
    ) -> tuple[int, str, str]:
        exit_code = main(('validate', str(path), *options), validator or FakeValidator())
        captured = self.capsys.readouterr()
        return exit_code, captured.out, captured.err


@pytest.fixture
def validate_cli(capsys: pytest.CaptureFixture[str]) -> ValidateCli:
    return ValidateCli(capsys=capsys)


@pytest.fixture
def unreadable_file(hook_root: HookRoot) -> Path:
    path = hook_root.write_plugin(SOUND)
    path.chmod(0)
    if os.access(path, os.R_OK):
        pytest.skip('this user can read a mode 000 file')

    return path


class TestVerdict:
    bad_group = hooks_on('PreToolUse', command_handler(), matcher=7)
    bad_handlers = on_bash(
        command_handler(),
        command_handler(bogus=1),
        *(command_handler() for _ in range(8)),
        command_handler(bogus=1),
    )

    def error_lines(self, result: tuple[int, str, str]) -> list[str]:
        exit_code, output, _ = result
        assert exit_code == 1
        return [line for line in output.splitlines() if line.startswith('error')]

    def test_a_sound_file_passes(self, validate_cli: ValidateCli, hook_root: HookRoot) -> None:
        path = hook_root.write_plugin(SOUND)

        assert validate_cli.run(path) == (0, f'PASS {path}: 0 error(s), 0 warning(s)\n', '')

    def test_a_warning_fails_only_with_strict(
        self, validate_cli: ValidateCli, hook_root: HookRoot
    ) -> None:
        path = hook_root.write_plugin(hooks_on('PreToolUse', command_handler()))

        assert validate_cli.run(path)[0] == 0
        assert validate_cli.run(path, '--strict')[0] == 1

    def test_a_handler_both_passes_reject_is_one_line(
        self, validate_cli: ValidateCli, hook_root: HookRoot
    ) -> None:
        validator = FakeValidator(
            findings=(
                error('hooks: hooks.PreToolUse.0.hooks.1: Invalid command hook'),
                error('hooks: hooks.PreToolUse.0.hooks.10: Invalid command hook'),
            )
        )

        result = validate_cli.run(hook_root.write_plugin(self.bad_handlers), validator=validator)

        assert self.error_lines(result) == [
            'error: hooks.PreToolUse.0.hooks.1: Object contains unknown field `bogus`',
            'error: hooks.PreToolUse.0.hooks.10: Object contains unknown field `bogus`',
        ]

    def test_claude_s_findings_at_other_places_are_kept(
        self, validate_cli: ValidateCli, hook_root: HookRoot
    ) -> None:
        validator = FakeValidator(
            findings=(error('hooks: hooks.PreToolUse.0.hooks.0: Invalid command hook'),)
        )

        result = validate_cli.run(hook_root.write_plugin(self.bad_group), validator=validator)

        assert self.error_lines(result) == [
            'error: hooks.PreToolUse.0: Expected `str`, got `int` - at `$.matcher`',
            'error: hooks: hooks.PreToolUse.0.hooks.0: Invalid command hook',
        ]

    def test_claude_s_warnings_are_shown(
        self, validate_cli: ValidateCli, hook_root: HookRoot
    ) -> None:
        validator = FakeValidator(findings=(warning('reported by claude'),))

        exit_code, output, _ = validate_cli.run(hook_root.write_plugin(SOUND), validator=validator)

        assert exit_code == 0
        assert 'warning: reported by claude' in output


class TestStaging:
    def test_a_plugin_file_is_handed_to_claude_unchanged(
        self, validate_cli: ValidateCli, hook_root: HookRoot
    ) -> None:
        path = hook_root.write_plugin(SOUND, description='Formats')
        validator = FakeValidator()

        assert validate_cli.run(path, validator=validator)[0] == 0
        assert [sorted(files) for files in validator.staged] == [
            [MANIFEST_PATH, 'hooks/hooks.json']
        ]
        assert validator.staged[0]['hooks/hooks.json'] == path.read_text(encoding='utf-8')

    def test_only_the_hooks_of_a_settings_file_are_handed_to_claude(
        self, validate_cli: ValidateCli, hook_root: HookRoot
    ) -> None:
        hooks = on_bash(command_handler('true'))
        path = hook_root.write_settings(hooks, model='x')
        validator = FakeValidator()

        assert validate_cli.run(path, validator=validator)[0] == 0
        assert json.loads(validator.staged[0]['hooks/hooks.json']) == {'hooks': hooks}


class TestNoVerdict:
    def assert_not_checked(self, result: tuple[int, str, str], reason: str) -> None:
        exit_code, output, problem = result

        assert (exit_code, output) == (2, '')
        assert reason in problem

    @unusable_settings_cases()
    def test_a_settings_file_without_readable_hooks_exits_two(
        self, validate_cli: ValidateCli, tmp_path: Path, text: str
    ) -> None:
        path = tmp_path.joinpath('settings.json')
        path.write_text(text, encoding='utf-8')

        self.assert_not_checked(validate_cli.run(path), str(path))

    def test_a_path_that_is_not_a_file_exits_two(
        self, validate_cli: ValidateCli, tmp_path: Path
    ) -> None:
        self.assert_not_checked(validate_cli.run(tmp_path), 'is not a file')

    def test_an_unreadable_file_is_named(
        self, validate_cli: ValidateCli, unreadable_file: Path
    ) -> None:
        self.assert_not_checked(validate_cli.run(unreadable_file), str(unreadable_file))

    def test_a_validator_that_cannot_run_exits_two(
        self, validate_cli: ValidateCli, hook_root: HookRoot
    ) -> None:
        validator = FakeValidator(problem=UnreadableReportError(reason='not JSON'))

        result = validate_cli.run(hook_root.write_plugin(SOUND), validator=validator)

        self.assert_not_checked(result, 'no JSON report')
