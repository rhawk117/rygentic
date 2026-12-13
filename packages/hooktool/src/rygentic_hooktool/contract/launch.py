"""Runs a hook script the way Claude Code does: JSON on stdin, no shell."""

import asyncio
import shutil
import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from rygentic_hooktool.errors import (
    InterpreterMissingError,
    ScriptMissingError,
    ScriptNotStartedError,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


@dataclass(slots=True, kw_only=True, frozen=True)
class Interpreter:
    candidates: tuple[str, ...]
    arguments: tuple[str, ...] = ()


def default_interpreters() -> dict[str, Interpreter]:
    node = Interpreter(candidates=('node',))
    return {
        '.py': Interpreter(candidates=(sys.executable,)),
        '.sh': Interpreter(candidates=('bash',)),
        '.ps1': Interpreter(candidates=('pwsh', 'powershell'), arguments=('-File',)),
        '.js': node,
        '.mjs': node,
        '.cjs': node,
    }


@dataclass(slots=True, kw_only=True, frozen=True)
class Interpreters:
    by_suffix: dict[str, Interpreter] = field(default_factory=default_interpreters)

    def for_script(self, script: Path) -> Interpreter | None:
        return self.by_suffix.get(script.suffix.lower())


@dataclass(slots=True, kw_only=True, frozen=True)
class HookRun:
    exit_code: int
    stdout: str
    stderr: str


def hook_command(script: Path) -> tuple[str, ...]:
    if not script.is_file():
        raise ScriptMissingError(path=script)

    path = str(script.resolve())
    interpreter = Interpreters().for_script(script)
    if interpreter is None:
        return (path,)

    executable = next(filter(None, map(shutil.which, interpreter.candidates)), None)
    if executable is None:
        raise InterpreterMissingError(path=script, candidates=interpreter.candidates)

    return (executable, *interpreter.arguments, path)


async def start_hook(command: Sequence[str]) -> asyncio.subprocess.Process:
    try:
        return await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as problem:
        raise ScriptNotStartedError(command=command, reason=str(problem)) from problem


async def run_hook(command: Sequence[str], stdin_text: str, seconds: float) -> HookRun | None:
    process = await start_hook(command)
    try:
        async with asyncio.timeout(seconds):
            stdout, stderr = await process.communicate(stdin_text.encode())
            exit_code = await process.wait()
    except TimeoutError:
        return None
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()

    return HookRun(
        exit_code=exit_code,
        stdout=stdout.decode(errors='replace'),
        stderr=stderr.decode(errors='replace'),
    )
