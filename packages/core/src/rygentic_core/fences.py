"""Finds the lines of a Markdown text that are not inside a fenced code block."""

import io
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

FENCE = re.compile(r'\s*(?:(?:[-*+]|\d{1,9}[.)])\s+)*(?P<marker>`{3,}(?=[^`]*$)|~{3,})')


def split_lines(text: str) -> list[str]:
    return [line.removesuffix('\n') for line in io.StringIO(text, newline=None)]


def opening_marker(line: str) -> str:
    fence = FENCE.match(line)
    return str(fence['marker']) if fence else ''


def closes_fence(line: str, marker: str) -> bool:
    text = line.strip()
    return len(text) >= len(marker) and not text.strip(marker[0])


def unfenced_lines(text: str) -> Iterator[tuple[int, str]]:
    marker = ''
    for number, line in enumerate(split_lines(text), start=1):
        if marker:
            marker = '' if closes_fence(line, marker) else marker
            continue

        marker = opening_marker(line)
        if not marker:
            yield number, line
