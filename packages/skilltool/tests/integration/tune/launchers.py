"""Writes executables that stand in for `claude`."""

import shlex
import stat
import sys
from typing import TYPE_CHECKING

import msgspec

from packages.skilltool.tests.integration.tune import fake_claude

if TYPE_CHECKING:
    from pathlib import Path


def write_launcher(path: Path, command: str) -> Path:
    path.write_text(f'#!/bin/sh\n{command}\n', encoding='utf-8')
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def write_fake_claude(path: Path, behavior: fake_claude.FakeBehavior) -> Path:
    encoded = msgspec.json.encode(behavior).decode()
    command = shlex.join((sys.executable, fake_claude.__file__, encoded))
    return write_launcher(path, f'exec {command} "$@"')
