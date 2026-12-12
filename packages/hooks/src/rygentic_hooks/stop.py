"""Reminds Claude of the project checks when Python files changed since the last reminder."""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_hooks.claude import StopOutput

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_hooks.claude import Stop
    from rygentic_hooks.toolchain import Toolchain


@dataclass(slots=True, kw_only=True, frozen=True)
class ProjectCheck:
    name: str
    command: str

    @property
    def listing(self) -> str:
        return f'- **{self.name}**: `{self.command}`'


@dataclass(slots=True, kw_only=True, frozen=True)
class ReminderOptions:
    marker_name: str = 'rygentic-stop-reminder'
    file_patterns: tuple[str, ...] = ('*.py', '*.pyi')
    checks: tuple[ProjectCheck, ...] = (
        ProjectCheck(name='Lint', command='uv run ruff check'),
        ProjectCheck(name='Format', command='uv run ruff format --check'),
        ProjectCheck(name='Types', command='uv run ty check'),
        ProjectCheck(name='Tests', command='uv run pytest'),
    )
    guidance: str = "Before reporting back to the user, verify your work if you haven't already."


@dataclass(slots=True, kw_only=True, frozen=True)
class ReminderMarker:
    path: Path

    @property
    def last_reminder(self) -> int:
        return self.path.stat().st_mtime_ns if self.path.is_file() else 0

    def select_changed_since(self, files: Sequence[Path]) -> tuple[Path, ...]:
        last_reminder = self.last_reminder
        return tuple(file for file in files if file.stat().st_mtime_ns > last_reminder)

    def advance(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch()


def render_reminder(options: ReminderOptions) -> str:
    listings = (check.listing for check in options.checks)
    return '\n'.join((
        '<project_reminder>',
        options.guidance,
        '<commands>',
        *listings,
        '</commands>',
        '</project_reminder>',
    ))


def select_unreminded(files: Sequence[Path], marker: ReminderMarker) -> tuple[Path, ...]:
    changed = marker.select_changed_since(files)
    marker.advance()
    return changed


@dataclass(slots=True, kw_only=True, frozen=True)
class ReminderHandler:
    toolchain: Toolchain
    options: ReminderOptions = field(default_factory=ReminderOptions)

    async def handle(self, payload: Stop) -> StopOutput | None:
        files = await self.find_changed_files()
        if payload.scratchpad_dir is not None:
            marker = ReminderMarker(path=Path(payload.scratchpad_dir, self.options.marker_name))
            files = await asyncio.to_thread(select_unreminded, files, marker)

        if payload.stop_hook_active or not files:
            return None

        return StopOutput(additional_context=render_reminder(self.options))

    async def find_changed_files(self) -> tuple[Path, ...]:
        status = await self.toolchain.run(
            'git',
            'status',
            '--porcelain',
            '--no-renames',
            '--untracked-files=all',
            '-z',
            '--',
            *self.options.file_patterns,
        )
        names = [entry[3:] for entry in status.output.split('\0') if entry]
        paths = map(self.toolchain.project_dir.joinpath, names)
        return tuple(filter(Path.is_file, paths))
