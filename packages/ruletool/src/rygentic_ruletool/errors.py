"""What stops a rule or a project from being checked."""

from typing import TYPE_CHECKING

from rygentic_core.errors import CannotCheckError

if TYPE_CHECKING:
    from pathlib import Path


class TargetMissingError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} is not a file or a directory')
