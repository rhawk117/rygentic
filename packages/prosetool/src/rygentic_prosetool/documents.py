"""The documents named on the command line, read from files or stdin."""

from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from rygentic_core.files import read_text_file

from rygentic_prosetool.errors import UnreadableStdinError

STDIN = '-'
EXCERPT_LIMIT = 80


@dataclass(slots=True, kw_only=True, frozen=True)
class Document:
    source: str
    text: str


@dataclass(slots=True, kw_only=True, frozen=True)
class DocumentReader:
    stdin: BinaryIO

    def read_stdin(self) -> Document:
        try:
            return Document(source='<stdin>', text=self.stdin.read().decode('utf-8'))
        except (OSError, UnicodeError) as problem:
            raise UnreadableStdinError(reason=str(problem)) from problem

    def read_document(self, path: str) -> Document:
        if path == STDIN:
            return self.read_stdin()

        return Document(source=path, text=read_text_file(Path(path)))


def shorten_excerpt(text: str) -> str:
    return ' '.join(text.split())[:EXCERPT_LIMIT]
