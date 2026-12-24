"""Groups the prose of a document into the passages a rule is matched against."""

import re
from copy import replace
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_core.fences import split_lines

from rygentic_prosetool.prose import LITERAL, SECONDHAND, ProseLine, mask_spans, select_prose

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

    from rygentic_prosetool.rule import Scope

BLOCK_START = re.compile(r'\s*(?:(?:[-*+]|\d{1,9}[.)]|#{1,6})\s|\|)')
HEADING = re.compile(r'#{1,6}\s')
SKIPPED = '\N{OBJECT REPLACEMENT CHARACTER}'

type Passages = dict[Scope, list[Passage]]


@dataclass(slots=True, kw_only=True, frozen=True)
class Position:
    line: int
    column: int
    paragraph: int


@dataclass(slots=True, kw_only=True, frozen=True)
class Passage:
    lines: tuple[ProseLine, ...]

    @property
    def text(self) -> str:
        return '\n'.join(line.text for line in self.lines)

    def find_position(self, offset: int) -> Position:
        before = self.text[:offset]
        line = self.lines[before.count('\n')]
        _, _, preceding = before.rpartition('\n')
        return Position(line=line.number, column=len(preceding) + 1, paragraph=line.paragraph)


def starts_block(line: ProseLine, previous: ProseLine) -> bool:
    return (
        line.paragraph != previous.paragraph
        or bool(BLOCK_START.match(line.text))
        or bool(HEADING.match(previous.text))
    )


def group_blocks(lines: Iterable[ProseLine]) -> Iterator[Passage]:
    block: list[ProseLine] = []
    for line in lines:
        if block and starts_block(line, block[-1]):
            yield Passage(lines=tuple(block))
            block = []

        block.append(line)

    if block:
        yield Passage(lines=tuple(block))


def mask_passage(passage: Passage, spans: re.Pattern[str]) -> Passage:
    masked = mask_spans(passage.text, spans).split('\n')
    pairs = zip(passage.lines, masked, strict=True)
    return Passage(lines=tuple(replace(line, text=text) for line, text in pairs))


def fill_gaps(text: str, prose: Sequence[ProseLine]) -> Iterator[ProseLine]:
    found = {line.number: line for line in prose}
    for number, line in enumerate(split_lines(text), start=1):
        placeholder = SKIPPED if line.strip() else ''
        gap = ProseLine(number=number, paragraph=number, text=placeholder)
        yield found.get(number, gap)


def read_passages(text: str) -> Passages:
    blocks = list(group_blocks(select_prose(text)))
    masked = [mask_passage(block, SECONDHAND) for block in blocks]
    prose = [*block.lines for block in masked]
    return {
        'raw': blocks,
        'links': [mask_passage(block, LITERAL) for block in blocks],
        'block': masked,
        'document': [Passage(lines=tuple(fill_gaps(text, prose)))],
    }
