import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_hooks.claude import Stop
from rygentic_hooks.stop import ReminderHandler, ReminderOptions, render_reminder
from rygentic_hooks.toolchain import Toolchain

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_hooks.claude import StopOutput


@dataclass(slots=True, kw_only=True, frozen=True)
class ReminderHarness:
    project_dir: Path
    scratchpad_dir: Path

    def edit(self, name: str, *, seconds_ahead: int = 0) -> None:
        path = self.project_dir.joinpath(name)
        path.write_text('x = 1\n', encoding='utf-8')
        modified = path.stat().st_mtime_ns + seconds_ahead * 1_000_000_000
        os.utime(path, ns=(modified, modified))

    async def stop(self, *, active: bool = False) -> StopOutput | None:
        handler = ReminderHandler(toolchain=Toolchain(project_dir=self.project_dir))
        payload = Stop(stop_hook_active=active, scratchpad_dir=str(self.scratchpad_dir))
        return await handler.handle(payload)


@pytest.fixture
async def harness(tmp_path: Path) -> ReminderHarness:
    project_dir = tmp_path.joinpath('project')
    project_dir.mkdir()
    await Toolchain(project_dir=project_dir).run('git', 'init', '--quiet')
    scratchpad_dir = tmp_path.joinpath('scratchpad')
    return ReminderHarness(project_dir=project_dir, scratchpad_dir=scratchpad_dir)


class TestReminderHandler:
    async def test_a_clean_tree_is_silent(self, harness: ReminderHarness) -> None:
        assert await harness.stop() is None

    async def test_other_files_are_silent(self, harness: ReminderHarness) -> None:
        harness.edit('notes.md')
        assert await harness.stop() is None

    async def test_a_changed_python_file_is_reminded(self, harness: ReminderHarness) -> None:
        harness.edit('module one.py')
        output = await harness.stop()
        assert output
        assert output.additional_context == render_reminder(ReminderOptions())

    async def test_the_same_change_is_reminded_once(self, harness: ReminderHarness) -> None:
        harness.edit('module.py')
        assert await harness.stop()
        assert await harness.stop() is None

    async def test_a_later_edit_is_reminded_again(self, harness: ReminderHarness) -> None:
        harness.edit('module.py')
        await harness.stop()
        harness.edit('module.py', seconds_ahead=60)
        assert await harness.stop()

    async def test_a_continued_stop_is_silent_and_counts_as_reminded(
        self, harness: ReminderHarness
    ) -> None:
        harness.edit('module.py')
        assert await harness.stop(active=True) is None
        assert await harness.stop() is None
