import json
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.files import write_files
from rygentic_hooktool.main import main

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(slots=True, kw_only=True, frozen=True)
class HookCli:
    root: Path
    capsys: pytest.CaptureFixture[str]

    def write(self, name: str, text: str) -> Path:
        write_files(self.root, {name: text})
        return self.root.joinpath(name)

    def run(
        self, script: Path, *options: str, payload: str = 'payload.json'
    ) -> tuple[int, str, str]:
        exit_code = main(('test', str(script), str(self.root.joinpath(payload)), *options))
        captured = self.capsys.readouterr()
        return exit_code, captured.out, captured.err


@pytest.fixture
def hook_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> HookCli:
    write_files(
        tmp_path,
        {
            'payload.json': json.dumps({'hook_event_name': 'PreToolUse', 'tool_name': 'Bash'}),
            'session.json': json.dumps({'hook_event_name': 'SessionStart'}),
            'broken.json': '{not json',
        },
    )
    return HookCli(root=tmp_path, capsys=capsys)


@pytest.fixture
def no_programs_on_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('PATH', str(tmp_path.joinpath('empty')))


@pytest.fixture
def bash_on_path() -> None:
    if shutil.which('bash') is None:
        pytest.skip('bash is not installed')


class TestVerdict:
    allow = (
        'import json, sys\n'
        'payload = json.load(sys.stdin)\n'
        "decision = 'allow' if payload['tool_name'] == 'Bash' else 'deny'\n"
        "print(json.dumps({'hookSpecificOutput': {'permissionDecision': decision}}))\n"
    )
    block_bad_json = (
        'import json, sys\n'
        'try:\n'
        '    json.load(sys.stdin)\n'
        'except ValueError:\n'
        "    sys.exit('not JSON' and 2)\n"
    )
    sleep = 'import time\ntime.sleep(30)\n'
    prints_text = "print('Branch: main')\n"

    def test_the_script_reads_the_payload_and_its_output_is_checked(
        self, hook_cli: HookCli
    ) -> None:
        field = 'hookSpecificOutput.permissionDecision'
        script = hook_cli.write('hook.py', self.allow)

        passed = hook_cli.run(script, '--expect-field', f'{field}=allow')
        exit_code, output, _ = hook_cli.run(script, '--expect-field', f'{field}=deny')

        assert passed == (0, 'PASS hook.py < payload.json: 0 error(s), 0 warning(s)\n', '')
        assert exit_code == 1
        assert f'{field}="allow", expected deny' in output

    def test_malformed_replaces_the_payload(self, hook_cli: HookCli) -> None:
        script = hook_cli.write('hook.py', self.block_bad_json)

        assert hook_cli.run(script, '--expect-silent')[0] == 0
        assert hook_cli.run(script, '--malformed', '--expect-exit', '2')[0] == 0

    def test_the_payload_names_the_event(self, hook_cli: HookCli) -> None:
        script = hook_cli.write('hook.py', self.prints_text)

        assert hook_cli.run(script, payload='session.json')[0] == 0
        assert hook_cli.run(script)[0] == 1

    def test_a_script_that_outlives_the_timeout_fails(self, hook_cli: HookCli) -> None:
        script = hook_cli.write('hook.py', self.sleep)

        exit_code, output, _ = hook_cli.run(script, '--timeout', '0.3')

        assert exit_code == 1
        assert 'timed out after 0.3 s' in output

    @pytest.mark.usefixtures('bash_on_path')
    def test_a_shell_script_runs_in_bash(self, hook_cli: HookCli) -> None:
        script = hook_cli.write('hook.sh', '[[ $(cat) == *Bash* ]] && exit 2\n')

        assert hook_cli.run(script, '--expect-exit', '2')[0] == 0

    def test_a_file_with_another_suffix_runs_directly(self, hook_cli: HookCli) -> None:
        script = hook_cli.write('hook', '#!/bin/sh\ncat >/dev/null\n')
        script.chmod(0o755)

        assert hook_cli.run(script, '--expect-silent')[0] == 0


class TestNoVerdict:
    def assert_not_checked(self, result: tuple[int, str, str], reason: str) -> None:
        exit_code, output, problem = result

        assert (exit_code, output) == (2, '')
        assert reason in problem

    def test_a_missing_script_exits_two(self, hook_cli: HookCli) -> None:
        result = hook_cli.run(hook_cli.root.joinpath('absent.py'))

        self.assert_not_checked(result, 'script not found')

    def test_a_script_that_cannot_start_exits_two(self, hook_cli: HookCli) -> None:
        result = hook_cli.run(hook_cli.write('hook', '#!/bin/sh\n'))

        self.assert_not_checked(result, 'did not start')

    @pytest.mark.usefixtures('no_programs_on_path')
    def test_a_missing_interpreter_is_named(self, hook_cli: HookCli) -> None:
        result = hook_cli.run(hook_cli.write('hook.ps1', ''))

        self.assert_not_checked(result, 'pwsh or powershell is not on PATH')

    def test_a_missing_payload_exits_two(self, hook_cli: HookCli) -> None:
        result = hook_cli.run(hook_cli.write('hook.py', ''), payload='absent.json')

        self.assert_not_checked(result, 'could not read')

    def test_a_payload_that_is_not_json_exits_two(self, hook_cli: HookCli) -> None:
        result = hook_cli.run(hook_cli.write('hook.py', ''), payload='broken.json')

        self.assert_not_checked(result, 'is not JSON')
