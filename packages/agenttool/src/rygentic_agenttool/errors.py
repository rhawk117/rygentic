"""What stops an agent file from being checked."""

from typing import TYPE_CHECKING

from rygentic_core.errors import CannotCheckError

if TYPE_CHECKING:
    from pathlib import Path


class NotMarkdownFileError(CannotCheckError):
    def __init__(self, *, path: Path) -> None:
        self.path = path
        super().__init__(f'{path} is not a .md file')
