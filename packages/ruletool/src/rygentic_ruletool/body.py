"""Checks the body of a rule file, which Claude reads whenever the rule applies."""

import re
from typing import TYPE_CHECKING

from rygentic_core.findings import warning
from rygentic_core.sections import SectionLayout, check_sections

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

RULE_LAYOUT = SectionLayout(
    required=('scope', 'conventions', 'examples', 'anti_patterns', 'verification'),
    optional=frozenset({'rationale'}),
)
LINE_LIMIT = 200
EMPHASIS_LIMIT = 1
EMPHASIS = re.compile(r'\b(?:IMPORTANT|ALWAYS|NEVER|MUST)\b')


def check_length(body: str) -> list[Finding]:
    lines = len(body.splitlines())
    if lines <= LINE_LIMIT:
        return []

    return [
        warning(f'{lines} lines; this loads whenever the rule applies, aim well under {LINE_LIMIT}')
    ]


def check_emphasis(body: str) -> list[Finding]:
    count = len(EMPHASIS.findall(body))
    if count <= EMPHASIS_LIMIT:
        return []

    return [
        warning(
            f'{count} emphasis markers (IMPORTANT/ALWAYS/NEVER/MUST); '
            'one per file at most keeps the one that matters visible'
        )
    ]


def check_body(body: str) -> list[Finding]:
    return [*check_sections(body, RULE_LAYOUT), *check_length(body), *check_emphasis(body)]
