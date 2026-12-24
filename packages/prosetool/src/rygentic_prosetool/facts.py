"""The facts a document states, and the text it has to carry over unchanged."""

import re
from dataclasses import dataclass
from itertools import groupby
from operator import attrgetter
from typing import TYPE_CHECKING, Literal

import msgspec
from rygentic_core.fences import split_lines

from rygentic_prosetool.passages import SKIPPED, read_passages
from rygentic_prosetool.prose import CURLY_APOSTROPHE, URL

if TYPE_CHECKING:
    from collections.abc import Iterator

    from rygentic_prosetool.passages import Passage, Passages
    from rygentic_prosetool.rule import Scope

type FactKind = Literal['number', 'name', 'link', 'quote', 'code', 'block']

UPPER = (
    r'[A-Z\N{LATIN CAPITAL LETTER A WITH GRAVE}-\N{LATIN CAPITAL LETTER O WITH DIAERESIS}'
    r'\N{LATIN CAPITAL LETTER O WITH STROKE}-\N{LATIN CAPITAL LETTER THORN}]'
)
QUOTE_MARKS = r'"\N{LEFT DOUBLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}'
NUMBER_WORDS = (
    'zero',
    'one',
    'two',
    'three',
    'four',
    'five',
    'six',
    'seven',
    'eight',
    'nine',
    'ten',
    'eleven',
    'twelve',
)
DIGITS = re.compile(r'\d+(?:[.,]\d+)*')
WORD = re.compile(r'\w+')
PARAMETER = rf'(?:utm_\w+|referrer)=[^&#\s)\]>`{QUOTE_MARKS}]*'
TRACKING = re.compile(rf'(?P<lead>[?&]){PARAMETER}(?:&{PARAMETER})*(?P<rest>&?)')


@dataclass(slots=True, kw_only=True, frozen=True)
class FactPattern:
    kind: FactKind
    scope: Scope
    pattern: re.Pattern[str]


FACT_PATTERNS = (
    FactPattern(
        kind='number',
        scope='block',
        pattern=re.compile(rf'\A\s*\d{{1,9}}[.)]\s|(?<![\w.,])(?P<value>{DIGITS.pattern})'),
    ),
    FactPattern(
        kind='name',
        scope='block',
        pattern=re.compile(
            rf'(?:\A|[.!?:]\W*\s)\W*{UPPER}[a-z]*(?!\w)|(?<!\w)(?!I\b)(?P<value>{UPPER}\w*)'
        ),
    ),
    FactPattern(
        kind='link',
        scope='links',
        pattern=re.compile(rf'(?P<value>(?<=\]\()[^)\s]+|{URL})'),
    ),
    FactPattern(
        kind='quote',
        scope='raw',
        pattern=re.compile(rf'`[^`]*`|[{QUOTE_MARKS}](?P<value>[^{QUOTE_MARKS}]+)[{QUOTE_MARKS}]'),
    ),
    FactPattern(kind='code', scope='raw', pattern=re.compile(r'`(?P<value>[^`]+)`')),
)


class Fact(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    kind: FactKind
    value: str
    line: int


@dataclass(slots=True, kw_only=True, frozen=True)
class Evidence:
    raw: str
    flat: str
    words: frozenset[str]
    numbers: frozenset[str]

    def mentions(self, fact: Fact) -> bool:
        if fact.kind == 'name':
            return fact.value.casefold() in self.words

        if fact.kind == 'number':
            return fact.value in self.numbers

        if fact.kind == 'block':
            return fact.value in self.raw

        return fact.value in self.flat


def drop_tracking(parameters: re.Match[str]) -> str:
    return str(parameters['lead']) if parameters['rest'] else ''


def flatten_text(text: str) -> str:
    untracked = TRACKING.sub(drop_tracking, CURLY_APOSTROPHE.sub("'", text))
    return ' '.join(untracked.split())


def normalize_number(number: str) -> str:
    return number.replace(',', '')


def match_facts(fact_pattern: FactPattern, passage: Passage) -> Iterator[Fact]:
    for match in fact_pattern.pattern.finditer(passage.text):
        if not (value := match['value']):
            continue

        flat = flatten_text(value)
        yield Fact(
            kind=fact_pattern.kind,
            value=normalize_number(flat) if fact_pattern.kind == 'number' else flat,
            line=passage.find_position(match.start('value')).line,
        )


def read_blocks(text: str, passages: Passages) -> Iterator[Fact]:
    lines = split_lines(text)
    (document,) = passages['document']
    for placeholder, run in groupby(document.lines, key=attrgetter('text')):
        if placeholder != SKIPPED:
            continue

        numbers = [line.number for line in run]
        block = '\n'.join(lines[number - 1] for number in numbers)
        yield Fact(kind='block', value=block, line=min(numbers))


def read_facts(text: str) -> list[Fact]:
    passages = read_passages(text)
    stated = [
        *match_facts(fact_pattern, passage)
        for fact_pattern in FACT_PATTERNS
        for passage in passages[fact_pattern.scope]
    ]
    return sorted([*stated, *read_blocks(text, passages)], key=attrgetter('line'))


def read_evidence(text: str) -> Evidence:
    passages = read_passages(text)
    flat = flatten_text('\n'.join([text, *(passage.text for passage in passages['raw'])]))
    words = frozenset(word.casefold() for word in WORD.findall(text))
    digits = map(normalize_number, DIGITS.findall(text))
    spelled = (str(value) for value, word in enumerate(NUMBER_WORDS) if word in words)
    return Evidence(
        raw='\n'.join(split_lines(text)),
        flat=flat,
        words=words,
        numbers=frozenset((*digits, *spelled)),
    )
