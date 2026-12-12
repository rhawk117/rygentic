"""Reasons a target could not be checked at all, as opposed to findings about it."""


class CannotCheckError(Exception):
    pass


class ClaudeMissingError(CannotCheckError):
    def __init__(self, *, executable: str) -> None:
        self.executable = executable
        super().__init__(f'{executable} is not on PATH: npm install -g @anthropic-ai/claude-code')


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
