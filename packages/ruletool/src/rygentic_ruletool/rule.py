"""Checks one rule file: its frontmatter and its sections."""

from typing import TYPE_CHECKING

from rygentic_core.files import read_text_file
from rygentic_core.frontmatter import parse_markdown

from rygentic_ruletool.body import check_body
from rygentic_ruletool.fields import check_frontmatter

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_core.findings import Finding


def check_rule(text: str) -> list[Finding]:
    rule = parse_markdown(text)
    return [*check_frontmatter(rule), *check_body(rule.body)]


def check_rule_file(path: Path) -> list[Finding]:
    return check_rule(read_text_file(path))
