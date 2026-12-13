"""Splits a Markdown file from its YAML frontmatter and decodes the fields."""

import datetime as dt
import io
from dataclasses import dataclass

import msgspec

FENCE = '---'

type Fields = dict[str, object]


@dataclass(slots=True, kw_only=True, frozen=True)
class FrontmatterBlock:
    opening: str
    frontmatter: str
    closing: str
    body: str

    def render(self) -> str:
        return f'{self.opening}{self.frontmatter}{self.closing}{self.body}'


@dataclass(slots=True, kw_only=True, frozen=True)
class MarkdownText:
    fields: Fields | None
    body: str
    key_problem: str | None = None
    yaml_problem: str | None = None


def is_fence(line: str) -> bool:
    return line.rstrip() == FENCE


def split_frontmatter(text: str) -> FrontmatterBlock | None:
    lines = list(io.StringIO(text, newline=''))
    if not lines or not is_fence(lines[0]):
        return None

    closing = next((index for index, line in enumerate(lines) if index and is_fence(line)), 0)
    if not closing:
        return None

    return FrontmatterBlock(
        opening=lines[0],
        frontmatter=''.join(lines[1:closing]),
        closing=lines[closing],
        body=''.join(lines[closing + 1 :]),
    )


def find_key_problem(fields: dict[object, object]) -> str | None:
    dates = (dt.date, dt.datetime)
    try:
        msgspec.convert(fields, Fields, builtin_types=dates)
    except msgspec.ValidationError as problem:
        return f'frontmatter keys must be strings ({problem})'

    return None


def select_string_keys(fields: dict[object, object]) -> Fields:
    return {key: value for key, value in fields.items() if isinstance(key, str)}


def parse_markdown(text: str) -> MarkdownText:
    if not (block := split_frontmatter(text)):
        return MarkdownText(fields=None, body=text)

    try:
        fields = msgspec.yaml.decode(block.frontmatter)
    except msgspec.DecodeError as problem:
        first_line = next(iter(str(problem).splitlines()), type(problem).__name__)
        return MarkdownText(fields=None, body=block.body, yaml_problem=first_line)

    if fields is None:
        return MarkdownText(fields={}, body=block.body)

    if not isinstance(fields, dict):
        return MarkdownText(fields=None, body=block.body)

    return MarkdownText(
        fields=select_string_keys(fields),
        body=block.body,
        key_problem=find_key_problem(fields),
    )
