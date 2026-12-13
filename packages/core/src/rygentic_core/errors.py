"""Reasons a target could not be checked at all, as opposed to findings about it."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


class CannotCheckError(Exception):
    pass


class UnreadableFileError(CannotCheckError):
    def __init__(self, *, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f'could not read {path}: {reason}')


class StagingFailedError(CannotCheckError):
    def __init__(self, *, reason: str) -> None:
        self.reason = reason
        super().__init__(f'could not stage a copy for claude: {reason}')


class UnparsedFrontmatterError(CannotCheckError):
    def __init__(self, *, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(
            f'{path}: frontmatter is not valid YAML ({reason}); the field checks could not run'
        )


class ClaudeMissingError(CannotCheckError):
    def __init__(self, *, executable: str) -> None:
        self.executable = executable
        super().__init__(f'{executable} is not on PATH: npm install -g @anthropic-ai/claude-code')


class ClaudeNotStartedError(CannotCheckError):
    def __init__(self, *, executable: str, reason: str) -> None:
        self.executable = executable
        self.reason = reason
        super().__init__(f'could not start {executable}: {reason}')


class UnreadableReportError(CannotCheckError):
    def __init__(self, *, reason: str) -> None:
        self.reason = reason
        super().__init__(f'claude plugin validate printed no JSON report: {reason}')


class UnexplainedFailureError(CannotCheckError):
    def __init__(self, *, exit_code: int, detail: str) -> None:
        self.exit_code = exit_code
        self.detail = detail
        super().__init__(
            f'claude plugin validate exited {exit_code} with no error finding: {detail}'
        )
