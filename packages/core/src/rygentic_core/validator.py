"""Runs Claude Code's own `claude plugin validate` and reads its findings."""

import asyncio
import shutil
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import msgspec

from rygentic_core.errors import (
    ClaudeMissingError,
    ClaudeNotStartedError,
    UnexplainedFailureError,
    UnreadableReportError,
)
from rygentic_core.findings import count_level, error, warning

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_core.findings import Finding


class ReportItem(msgspec.Struct, frozen=True, kw_only=True):
    message: str
    path: str | None = None

    @property
    def text(self) -> str:
        return ': '.join(filter(None, (self.path, self.message)))


class ReportSection(msgspec.Struct, frozen=True, kw_only=True):
    errors: tuple[ReportItem, ...] = ()
    warnings: tuple[ReportItem, ...] = ()

    @property
    def findings(self) -> list[Finding]:
        errors = [error(item.text) for item in self.errors]
        warnings = [warning(item.text) for item in self.warnings]
        return errors + warnings


class Report(msgspec.Struct, frozen=True, kw_only=True):
    manifest: ReportSection | None = None
    contents: tuple[ReportSection, ...] = ()


@runtime_checkable
class PluginValidator(Protocol):
    async def validate(self, target: Path, *, include_manifest: bool = True) -> list[Finding]: ...


def parse_report(output: str | bytes, *, include_manifest: bool = True) -> list[Finding]:
    try:
        report = msgspec.json.decode(output, type=Report)
    except msgspec.DecodeError as problem:
        raise UnreadableReportError(reason=str(problem)) from problem

    sections = report.contents
    if include_manifest and report.manifest:
        sections = (report.manifest, *sections)

    return list(chain.from_iterable(section.findings for section in sections))


async def start_validation(executable: str, target: Path) -> asyncio.subprocess.Process:
    try:
        return await asyncio.create_subprocess_exec(
            executable,
            'plugin',
            'validate',
            str(target),
            '--json',
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as problem:
        raise ClaudeNotStartedError(executable=executable, reason=str(problem)) from problem


@dataclass(slots=True, kw_only=True, frozen=True)
class ClaudeValidator:
    executable: str = 'claude'

    async def validate(self, target: Path, *, include_manifest: bool = True) -> list[Finding]:
        resolved = shutil.which(self.executable)
        if resolved is None:
            raise ClaudeMissingError(executable=self.executable)

        process = await start_validation(resolved, target)
        output, errors = await process.communicate()
        exit_code = await process.wait()
        findings = parse_report(output, include_manifest=include_manifest)
        if exit_code and not count_level(findings, 'error'):
            raise UnexplainedFailureError(
                exit_code=exit_code,
                detail=errors.decode(errors='replace').strip(),
            )

        return findings
