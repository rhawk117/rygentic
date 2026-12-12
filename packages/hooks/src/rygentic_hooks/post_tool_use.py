"""Fixes and formats Python files after a Write or Edit and reports diagnostics after a Read."""

import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_hooks.claude import Edit, PostToolUseOutput, Read, Write, read_file_tool_call
from rygentic_hooks.toolchain import PythonSources

if TYPE_CHECKING:
    from rygentic_hooks.claude import PostToolUse
    from rygentic_hooks.toolchain import CompletedRun, Toolchain


@dataclass(slots=True, kw_only=True, frozen=True)
class FormatHandler:
    toolchain: Toolchain
    sources: PythonSources = field(default_factory=PythonSources)
    notice: str = 'This file was automatically fixed and formatted.'
    deferred_fixes: str = 'F401'

    async def handle(self, payload: PostToolUse) -> PostToolUseOutput | None:
        call = read_file_tool_call(payload)
        if not isinstance(call, Write | Edit):
            return None

        file_path = call.tool_input.file_path
        if not self.sources.includes(Path(file_path)):
            return None

        runs = (await self.fix_lint(file_path), await self.format_source(file_path))
        if failures := [run.failure for run in runs if run.failed]:
            return PostToolUseOutput(additional_context='\n'.join(failures))

        if any(run.flagged for run in runs):
            return PostToolUseOutput(additional_context=self.notice)

        return None

    async def fix_lint(self, file_path: str) -> CompletedRun:
        return await self.toolchain.run_tool(
            'ruff',
            'check',
            '--fix-only',
            '--exit-non-zero-on-fix',
            '--unfixable',
            self.deferred_fixes,
            file_path,
        )

    async def format_source(self, file_path: str) -> CompletedRun:
        return await self.toolchain.run_tool(
            'ruff', 'format', '--exit-non-zero-on-format', file_path
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class DiagnosticOptions:
    pattern: str = r'^\S+:\d+:\d+: '

    def is_diagnostic(self, line: str) -> bool:
        return bool(re.match(self.pattern, line))

    def select_diagnostics(self, output: str) -> tuple[str, ...]:
        return tuple(filter(self.is_diagnostic, output.splitlines()))


@dataclass(slots=True, kw_only=True, frozen=True)
class DiagnoseHandler:
    toolchain: Toolchain
    sources: PythonSources = field(default_factory=PythonSources)
    options: DiagnosticOptions = field(default_factory=DiagnosticOptions)

    async def handle(self, payload: PostToolUse) -> PostToolUseOutput | None:
        call = read_file_tool_call(payload)
        if not isinstance(call, Read):
            return None

        path = Path(call.tool_input.file_path)
        if not self.sources.includes(path):
            return None

        async with asyncio.TaskGroup() as group:
            ruff = group.create_task(self.diagnose('ruff', 'check', '--no-fix', str(path)))
            ty = group.create_task(self.diagnose('ty', 'check', str(path)))

        if not (diagnostics := (*ruff.result(), *ty.result())):
            return None

        listed = '\n'.join(diagnostics)
        report = f'ruff and ty report for {path.name}:\n{listed}'
        return PostToolUseOutput(additional_context=report)

    async def diagnose(self, *command: str) -> tuple[str, ...]:
        checking = await self.toolchain.run_tool(
            *command, '--color', 'never', '--output-format', 'concise'
        )
        if checking.failed:
            return (checking.failure,)

        return self.options.select_diagnostics(checking.output)
