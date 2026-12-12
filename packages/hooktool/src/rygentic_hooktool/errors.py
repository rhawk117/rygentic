"""What stops a hooks file or a hook script from being checked."""

from typing import TYPE_CHECKING

from rygentic_core.errors import CannotCheckError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


class HooksFileMissingError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} is not a file')


class NotAnObjectError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} is not a JSON object, so its hooks could not be checked')


class HooksKeyMissingError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} has no top-level "hooks" key, so there is nothing to validate')


class PayloadNotJsonError(CannotCheckError):
    def __init__(self, *, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f'payload {path} is not JSON: {reason}')


class ScriptMissingError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'script not found: {path}')


class InterpreterMissingError(CannotCheckError):
    def __init__(self, *, path: Path, candidates: Sequence[str]) -> None:
        self.path = path
        self.candidates = candidates
        super().__init__(f'{" or ".join(candidates)} is not on PATH, so {path} cannot run')


class ScriptNotStartedError(CannotCheckError):
    def __init__(self, *, command: Sequence[str], reason: str) -> None:
        self.command = command
        self.reason = reason
        super().__init__(f'{" ".join(command)} did not start: {reason}')
