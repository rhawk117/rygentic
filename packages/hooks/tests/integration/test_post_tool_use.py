from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_hooks.claude import PostToolUse, ReadInput, WriteInput
from rygentic_hooks.post_tool_use import DiagnoseHandler, FormatHandler
from rygentic_hooks.toolchain import Toolchain

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_hooks.claude import PostToolUseOutput


UNFORMATTED = 'x=1\n'
FORMATTED = 'x = 1\n'
UNSORTED = 'import sys\nimport os\n\nprint(os.sep, sys.argv)\n'
SORTED = 'import os\nimport sys\n\nprint(os.sep, sys.argv)\n'
UNUSED_IMPORT = 'import os\n'


@pytest.fixture
def format_handler(repository_root: Path) -> FormatHandler:
    return FormatHandler(toolchain=Toolchain(project_dir=repository_root))


@pytest.fixture
def unformatted_source(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('module.py')
    path.write_text(UNFORMATTED, encoding='utf-8')
    return path


@pytest.fixture
def unsorted_source(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('unsorted.py')
    path.write_text(UNSORTED, encoding='utf-8')
    return path


@pytest.fixture
def unused_import_source(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('unused.py')
    path.write_text(UNUSED_IMPORT, encoding='utf-8')
    return path


class TestFormatHandler:
    def create_payload(self, tool_name: str, tool_input: msgspec.Struct) -> PostToolUse:
        arguments = msgspec.to_builtins(tool_input)
        return PostToolUse(tool_name=tool_name, tool_input=arguments)

    def assert_source(self, path: Path, text: str) -> None:
        assert path.read_text(encoding='utf-8') == text

    async def test_a_write_is_formatted_once(
        self, format_handler: FormatHandler, unformatted_source: Path
    ) -> None:
        payload = self.create_payload(
            'Write', WriteInput(file_path=str(unformatted_source), content='')
        )
        output = await format_handler.handle(payload)
        assert output
        assert output.additional_context == format_handler.notice
        assert await format_handler.handle(payload) is None
        self.assert_source(unformatted_source, FORMATTED)

    @pytest.mark.regression
    async def test_a_write_has_its_lint_fixed(
        self, format_handler: FormatHandler, unsorted_source: Path
    ) -> None:
        payload = self.create_payload(
            'Write', WriteInput(file_path=str(unsorted_source), content='')
        )
        output = await format_handler.handle(payload)
        assert output
        assert output.additional_context == format_handler.notice
        self.assert_source(unsorted_source, SORTED)

    async def test_an_unused_import_waits_for_its_first_use(
        self, format_handler: FormatHandler, unused_import_source: Path
    ) -> None:
        payload = self.create_payload(
            'Write', WriteInput(file_path=str(unused_import_source), content='')
        )
        assert await format_handler.handle(payload) is None
        self.assert_source(unused_import_source, UNUSED_IMPORT)

    async def test_a_read_is_not_formatted(
        self, format_handler: FormatHandler, unformatted_source: Path
    ) -> None:
        payload = self.create_payload('Read', ReadInput(file_path=str(unformatted_source)))
        assert await format_handler.handle(payload) is None
        self.assert_source(unformatted_source, UNFORMATTED)


@pytest.fixture
def diagnose_handler(repository_root: Path) -> DiagnoseHandler:
    return DiagnoseHandler(toolchain=Toolchain(project_dir=repository_root))


@pytest.fixture
def forced_color(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv('NO_COLOR', raising=False)
    monkeypatch.setenv('FORCE_COLOR', '1')
    monkeypatch.setenv('CLICOLOR_FORCE', '1')


@pytest.fixture
def broken_source(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('broken.py')
    path.write_text('print(missing)\n', encoding='utf-8')
    return path


@pytest.fixture
def clean_source(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('clean.py')
    path.write_text(FORMATTED, encoding='utf-8')
    return path


class TestDiagnoseHandler:
    async def read(self, handler: DiagnoseHandler, path: Path) -> PostToolUseOutput | None:
        arguments = msgspec.to_builtins(ReadInput(file_path=str(path)))
        return await handler.handle(PostToolUse(tool_name='Read', tool_input=arguments))

    @pytest.mark.regression
    @pytest.mark.usefixtures('forced_color')
    async def test_a_broken_file_reports_ruff_and_ty(
        self, diagnose_handler: DiagnoseHandler, broken_source: Path
    ) -> None:
        output = await self.read(diagnose_handler, broken_source)
        assert output
        assert 'undefined-name' in output.additional_context
        assert 'unresolved-reference' in output.additional_context

    async def test_a_clean_file_is_silent(
        self, diagnose_handler: DiagnoseHandler, clean_source: Path
    ) -> None:
        assert await self.read(diagnose_handler, clean_source) is None
