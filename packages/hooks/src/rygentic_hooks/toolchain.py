"""Runs the project's own commands and reports how they exited."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(slots=True, kw_only=True, frozen=True)
class CompletedRun:
    command: str
    exit_code: int
    output: str
    errors: str

    @property
    def failed(self) -> bool:
        return self.exit_code not in {0, 1}

    @property
    def flagged(self) -> bool:
        return self.exit_code == 1

    @property
    def failure(self) -> str:
        detail = next(iter(self.errors.splitlines()), 'no error output')
        return f'{self.command} exited {self.exit_code}: {detail}'


@dataclass(slots=True, kw_only=True, frozen=True)
class PythonSources:
    suffixes: tuple[str, ...] = ('.py', '.pyi')

    def includes(self, path: Path) -> bool:
        return path.suffix in self.suffixes


@dataclass(slots=True, kw_only=True, frozen=True)
class Toolchain:
    project_dir: Path

    async def run(self, *command: str) -> CompletedRun:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=self.project_dir,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        output, errors = await process.communicate()
        return CompletedRun(
            command=' '.join(command[:2]),
            exit_code=process.returncode or 0,
            output=output.decode(errors='replace'),
            errors=errors.decode(errors='replace'),
        )

    async def run_tool(self, *arguments: str) -> CompletedRun:
        return await self.run('uv', 'run', '--quiet', '--frozen', *arguments)
