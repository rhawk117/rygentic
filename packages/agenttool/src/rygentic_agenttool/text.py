"""Parses an agent file the way Claude Code does, tolerating a description with a bare colon."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
from rygentic_core.frontmatter import parse_markdown

if TYPE_CHECKING:
    from rygentic_core.frontmatter import FrontmatterBlock, MarkdownText

UNQUOTED_DESCRIPTION = re.compile(r'^description:[ \t]*(?P<value>[^\s"\'>|][^\r\n]*)', re.MULTILINE)


@dataclass(slots=True, kw_only=True, frozen=True)
class AgentText:
    markdown: MarkdownText
    unquoted_colon: bool = False


def quote_description(frontmatter: str, unquoted: re.Match[str]) -> str:
    quoted = msgspec.json.encode(unquoted['value']).decode()
    before = frontmatter[: unquoted.start('value')]
    after = frontmatter[unquoted.end('value') :]
    return f'{before}{quoted}{after}'


def has_colon_in_description(markdown: MarkdownText) -> bool:
    description = (markdown.fields or {}).get('description')
    return isinstance(description, str) and ':' in description


def parse_agent_text(block: FrontmatterBlock) -> AgentText:
    markdown = parse_markdown(block.render())
    unquoted = UNQUOTED_DESCRIPTION.search(block.frontmatter)
    if unquoted is None:
        return AgentText(markdown=markdown)

    if markdown.yaml_problem is None or ':' not in unquoted['value']:
        return AgentText(markdown=markdown, unquoted_colon=has_colon_in_description(markdown))

    frontmatter = quote_description(block.frontmatter, unquoted)
    text = f'{block.opening}{frontmatter}{block.closing}{block.body}'
    return AgentText(markdown=parse_markdown(text), unquoted_colon=True)
