"""Reads the files a check is about, and stages copies of them for Claude Code."""

import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.errors import StagingFailedError, UnreadableFileError

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

MANIFEST_PATH = '.claude-plugin/plugin.json'
STAGED_MANIFEST = '{"name": "staged"}'


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding='utf-8', newline='')
    except (OSError, UnicodeError) as problem:
        raise UnreadableFileError(path=path, reason=str(problem)) from problem


def write_files(root: Path, texts: Mapping[str, str]) -> None:
    for name, text in texts.items():
        path = root.joinpath(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8', newline='')


@contextmanager
def staged_files(texts: Mapping[str, str]) -> Generator[Path]:
    with tempfile.TemporaryDirectory() as staging:
        root = Path(staging)
        try:
            write_files(root, texts)
        except OSError as problem:
            raise StagingFailedError(reason=str(problem)) from problem

        yield root


def plugin_texts(texts: Mapping[str, str]) -> dict[str, str]:
    return {MANIFEST_PATH: STAGED_MANIFEST, **texts}
