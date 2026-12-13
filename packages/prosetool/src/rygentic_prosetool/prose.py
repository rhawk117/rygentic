"""Selects the lines of a document that its author wrote as prose."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_core.fences import split_lines, unfenced_lines
from rygentic_core.frontmatter import split_frontmatter

if TYPE_CHECKING:
    from collections.abc import Iterator

SECONDHAND = re.compile(
    r'`[^`\n]*`|\]\([^)\n]*\)|"[^"\n]*"'
    r'|\N{LEFT DOUBLE QUOTATION MARK}[^\N{RIGHT DOUBLE QUOTATION MARK}\n]*'
    r'\N{RIGHT DOUBLE QUOTATION MARK}'
)
BYTE_ORDER_MARK = '\N{ZERO WIDTH NO-BREAK SPACE}'
CURLY_APOSTROPHE = re.compile(r'[\N{LEFT SINGLE QUOTATION MARK}\N{RIGHT SINGLE QUOTATION MARK}]')


@dataclass(slots=True, kw_only=True, frozen=True)
class ProseLine:
    number: int
    paragraph: int
    text: str


def blank_interior(span: re.Match[str]) -> str:
    text = span.group()
    return f'{text[0]}{" " * (len(text) - 2)}{text[-1]}'


def mask_secondhand(text: str) -> str:
    return CURLY_APOSTROPHE.sub("'", SECONDHAND.sub(blank_interior, text))


def is_prose(line: str) -> bool:
    text = line.strip()
    return bool(text) and not text.startswith('>')


def numbered_body_lines(text: str) -> Iterator[tuple[int, str]]:
    block = split_frontmatter(text.removeprefix(BYTE_ORDER_MARK))
    if block is None:
        return unfenced_lines(text)

    skipped = len(split_lines(f'{block.opening}{block.frontmatter}{block.closing}'))
    return ((skipped + number, line) for number, line in unfenced_lines(block.body))


def select_prose(text: str) -> Iterator[ProseLine]:
    paragraph = 0
    previous = 0
    for number, line in numbered_body_lines(text):
        if not is_prose(line):
            continue

        if number != previous + 1 or not paragraph:
            paragraph = number

        previous = number
        yield ProseLine(number=number, paragraph=paragraph, text=mask_secondhand(line))
