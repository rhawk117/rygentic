"""Reasons a skill directory could not be checked."""

from typing import TYPE_CHECKING

from rygentic_core.errors import CannotCheckError

if TYPE_CHECKING:
    from pathlib import Path


class SkillDirectoryMissingError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} is not a directory')
