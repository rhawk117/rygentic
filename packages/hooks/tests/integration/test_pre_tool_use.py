from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_hooks.claude import EditInput, PreToolUse, WriteInput
from rygentic_hooks.pre_tool_use import SuppressionHandler

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_hooks.claude import PreToolUseOutput


SUPPRESSED = 'import os  # noqa: F401\n'


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return tmp_path.joinpath('module.py')


@pytest.fixture
def suppressed_source(source: Path) -> Path:
    source.write_text(SUPPRESSED, encoding='utf-8')
    return source


class TestSuppressionHandler:
    async def judge(self, tool_name: str, tool_input: msgspec.Struct) -> PreToolUseOutput | None:
        arguments = msgspec.to_builtins(tool_input)
        return await SuppressionHandler().handle(
            PreToolUse(tool_name=tool_name, tool_input=arguments)
        )

    async def judge_write(self, path: Path) -> PreToolUseOutput | None:
        return await self.judge('Write', WriteInput(file_path=str(path), content=SUPPRESSED))

    async def test_a_new_file_with_a_suppression_asks(self, source: Path) -> None:
        output = await self.judge_write(source)
        assert output
        assert output.permission_decision == 'ask'
        assert SUPPRESSED.strip() in output.permission_decision_reason

    async def test_rewriting_an_existing_suppression_is_silent(
        self, suppressed_source: Path
    ) -> None:
        assert await self.judge_write(suppressed_source) is None

    async def test_an_edit_that_adds_a_suppression_asks(self, source: Path) -> None:
        edit = EditInput(file_path=str(source), old_string='import os\n', new_string=SUPPRESSED)
        assert await self.judge('Edit', edit)

    async def test_other_file_types_are_silent(self, tmp_path: Path) -> None:
        assert await self.judge_write(tmp_path.joinpath('notes.md')) is None
