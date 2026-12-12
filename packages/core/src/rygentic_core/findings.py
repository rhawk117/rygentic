"""What a check found, and the verdict printed for a checked target."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Iterable

    import msgspec

type Level = Literal['error', 'warning', 'info']


@dataclass(slots=True, kw_only=True, frozen=True)
class Finding:
    level: Level
    message: str


def error(message: str) -> Finding:
    return Finding(level='error', message=message)


def warning(message: str) -> Finding:
    return Finding(level='warning', message=message)


def info(message: str) -> Finding:
    return Finding(level='info', message=message)


def count_level(findings: Iterable[Finding], level: Level) -> int:
    return sum(finding.level == level for finding in findings)


def decode_problem(problem: msgspec.ValidationError, *, builtin_errored: bool) -> list[Finding]:
    if builtin_errored:
        return []

    return [error(str(problem))]


@dataclass(slots=True, kw_only=True, frozen=True)
class Verdict:
    label: str
    findings: tuple[Finding, ...]
    strict: bool = False

    @property
    def errors(self) -> int:
        return count_level(self.findings, 'error')

    @property
    def warnings(self) -> int:
        return count_level(self.findings, 'warning')

    @property
    def infos(self) -> int:
        return count_level(self.findings, 'info')

    @property
    def failed(self) -> bool:
        return self.errors > 0 or (self.strict and self.warnings > 0)

    @property
    def exit_code(self) -> int:
        return int(self.failed)

    @property
    def summary(self) -> str:
        outcome = 'FAIL' if self.failed else 'PASS'
        counts = f'{self.errors} error(s), {self.warnings} warning(s)'
        if self.infos:
            counts = f'{counts}, {self.infos} info'

        return f'{outcome} {self.label}: {counts}'

    def render(self) -> str:
        lines = [f'{finding.level}: {finding.message}' for finding in self.findings]
        return '\n'.join([*lines, self.summary])
