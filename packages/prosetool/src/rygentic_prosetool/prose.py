"""Selects the lines of a document that its author wrote as prose, and masks the rest."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_core.fences import split_lines, unfenced_lines
from rygentic_core.frontmatter import split_frontmatter

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

URL = r'\bhttps?://[^\s<>)\]]*[^\s<>)\].,;:!?]'
QUOTED = (
    r'`[^`]*`|"[^"]*"'
    r'|\N{LEFT DOUBLE QUOTATION MARK}[^\N{RIGHT DOUBLE QUOTATION MARK}]*'
    r'\N{RIGHT DOUBLE QUOTATION MARK}'
)
LITERAL = re.compile(QUOTED)
SECONDHAND = re.compile(rf'{QUOTED}|\]\([^)\n]*\)|{URL}')
INTERIOR = re.compile(r'(?<=.)[^\n](?=.)|\w', re.DOTALL)
COMMENT = re.compile(r'(?P<code>`[^`\n]*`)|<!--.*?-->', re.DOTALL)
NOT_NEWLINE = re.compile(r'[^\n]')
LIST_ITEM = re.compile(r'\s*(?:[-*+]|\d{1,9}[.)])\s')
CODE_INDENT = ('    ', '\t')
BYTE_ORDER_MARK = '\N{ZERO WIDTH NO-BREAK SPACE}'
CURLY_APOSTROPHE = re.compile(r'[\N{LEFT SINGLE QUOTATION MARK}\N{RIGHT SINGLE QUOTATION MARK}]')

type NumberedLine = tuple[int, str]


@dataclass(slots=True, kw_only=True, frozen=True)
class ProseLine:
    number: int
    paragraph: int
    text: str


def blank_interior(span: re.Match[str]) -> str:
    return INTERIOR.sub(' ', span.group())


def mask_spans(text: str, spans: re.Pattern[str]) -> str:
    return CURLY_APOSTROPHE.sub("'", spans.sub(blank_interior, text))


def mask_secondhand(text: str) -> str:
    return mask_spans(text, SECONDHAND)


def blank_comment(span: re.Match[str]) -> str:
    return str(span['code'] or NOT_NEWLINE.sub(' ', span.group()))


def blank_comments(lines: Iterable[NumberedLine]) -> Iterator[NumberedLine]:
    numbered = dict(lines)
    text = ''.join(f'{line}\n' for line in numbered.values())
    return zip(numbered, split_lines(COMMENT.sub(blank_comment, text)), strict=True)


def drop_indented_code(lines: Iterable[NumberedLine]) -> Iterator[NumberedLine]:
    after_blank = True
    within_list = False
    for number, line in lines:
        if line.startswith(CODE_INDENT) and after_blank and not within_list:
            continue

        yield number, line
        after_blank = not line.strip()
        starts_item = bool(LIST_ITEM.match(line))
        is_indented = after_blank or line.startswith((' ', '\t'))
        within_list = starts_item or (within_list and is_indented)


def is_prose(line: str) -> bool:
    text = line.strip()
    return bool(text) and not text.startswith('>')


def numbered_body_lines(text: str) -> Iterator[NumberedLine]:
    unmarked = text.removeprefix(BYTE_ORDER_MARK)
    block = split_frontmatter(unmarked)
    if block is None:
        return unfenced_lines(unmarked)

    skipped = len(split_lines(f'{block.opening}{block.frontmatter}{block.closing}'))
    return ((skipped + number, line) for number, line in unfenced_lines(block.body))


def select_prose(text: str) -> Iterator[ProseLine]:
    paragraph = 0
    previous = 0
    for number, line in drop_indented_code(blank_comments(numbered_body_lines(text))):
        if not is_prose(line):
            continue

        if number != previous + 1 or not paragraph:
            paragraph = number

        previous = number
        yield ProseLine(number=number, paragraph=paragraph, text=line)
