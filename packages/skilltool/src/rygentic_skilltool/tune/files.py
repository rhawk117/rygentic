"""Reads text strictly and replaces files in one step."""

import shutil
import tempfile
from pathlib import Path

from rygentic_skilltool.tune.errors import NotUtf8Error


def read_utf8(path: Path) -> str:
    try:
        return path.read_bytes().decode('utf-8')
    except UnicodeDecodeError as problem:
        raise NotUtf8Error(path=path) from problem


def write_atomically(path: Path, data: bytes, *, suffix: str = '.tmp') -> None:
    prefix = f'.{path.name}.'

    with tempfile.NamedTemporaryFile(
        dir=path.parent,
        prefix=prefix,
        suffix=suffix,
        delete=True,
        delete_on_close=False,
    ) as staging:
        staging.write(data)
        staging.close()
        if path.exists():
            shutil.copymode(path, staging.name)

        Path(staging.name).replace(path)
