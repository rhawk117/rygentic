import asyncio
import shlex
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_core.errors import (
    ClaudeMissingError,
    ClaudeNotStartedError,
    UnexplainedFailureError,
)
from rygentic_core.findings import error
from rygentic_core.validator import ClaudeValidator

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_core.findings import Finding

CLEAN = '{"contents": []}'
FAILED = '{"contents": [{"errors": [{"message": "bad"}]}]}'


@dataclass(slots=True, kw_only=True, frozen=True)
class FakeClaude:
    folder: Path
    report: str = CLEAN
    exit_code: int = 0

    @property
    def target_file(self) -> Path:
        return self.folder.joinpath('target')

    def validate(self, target: Path) -> list[Finding]:
        executable = self.folder.joinpath('claude')
        lines = (
            '#!/bin/sh',
            f'printf %s "$3" > {shlex.quote(str(self.target_file))}',
            f'echo {shlex.quote(self.report)}',
            'echo details >&2',
            f'exit {self.exit_code}',
        )
        executable.write_text('\n'.join(lines), encoding='utf-8')
        executable.chmod(0o700)
        return asyncio.run(ClaudeValidator(executable=str(executable)).validate(target))


class TestClaudeValidator:
    folder_names = st.text(alphabet='ab \'"$;*', min_size=1, max_size=10)

    @pytest.mark.regression
    @given(name=folder_names)
    @example(name='my skills').via('the path was shell-quoted although no shell runs')
    def test_claude_receives_the_path_unchanged(
        self, tmp_path_factory: pytest.TempPathFactory, name: str
    ) -> None:
        claude = FakeClaude(folder=tmp_path_factory.mktemp('claude'))
        target = claude.folder.joinpath(name)

        claude.validate(target)

        assert claude.target_file.read_text(encoding='utf-8') == str(target)

    def test_a_failure_with_an_error_finding_is_reported_as_findings(self, tmp_path: Path) -> None:
        claude = FakeClaude(folder=tmp_path, report=FAILED, exit_code=1)

        assert claude.validate(tmp_path) == [error('bad')]

    def test_a_failure_without_an_error_finding_cannot_be_trusted(self, tmp_path: Path) -> None:
        claude = FakeClaude(folder=tmp_path, exit_code=3)

        with pytest.raises(UnexplainedFailureError) as raised:
            claude.validate(tmp_path)

        assert (raised.value.exit_code, raised.value.detail) == (3, 'details')

    async def test_a_missing_executable_is_named(self, tmp_path: Path) -> None:
        validator = ClaudeValidator(executable='no-such-claude')

        with pytest.raises(ClaudeMissingError, match='no-such-claude is not on PATH'):
            await validator.validate(tmp_path)

    @pytest.mark.regression
    async def test_an_executable_that_does_not_start_is_named(self, tmp_path: Path) -> None:
        executable = tmp_path.joinpath('claude')
        executable.write_text('#!/no/such/interpreter\n', encoding='utf-8')
        executable.chmod(0o700)
        validator = ClaudeValidator(executable=str(executable))

        with pytest.raises(ClaudeNotStartedError) as raised:
            await validator.validate(tmp_path)

        assert raised.value.executable == str(executable)
