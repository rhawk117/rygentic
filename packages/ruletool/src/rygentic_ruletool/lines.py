"""Checks the instructions of a file line by line."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_core.fences import unfenced_lines
from rygentic_core.findings import warning

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

    from rygentic_ruletool.files import InstructionFile

REFERENCE = re.compile(
    r'`(?P<path>[^`\s]*[/\\][^`\s]*\.[A-Za-z0-9]{1,6})`|\]\((?P<link>\.{0,2}/?[^)\s]+\.md)\)'
)
REFERENCE_CUES = (
    'because',
    'contains',
    'describes',
    'explains',
    'covers',
    'lists',
    'defines',
    'when',
    'why',
    'read it',
    'use it',
    'details on',
    'documents',
    'spec for',
)


@dataclass(slots=True, kw_only=True, frozen=True)
class LintTopic:
    name: str
    expression: str

    def is_mentioned(self, line: str) -> bool:
        return re.search(self.expression, line, re.IGNORECASE) is not None


LINT_TOPICS = (
    LintTopic(
        name='indentation',
        expression=r'\b(indent(ation)?|tabs?\s+(vs|versus|over)\s+spaces?|\d+[- ]space)\b',
    ),
    LintTopic(
        name='line length',
        expression=(
            r'\b(line[- ]length|max(imum)?\s+\d{2,3}\s+char|\d{2,3}\s+characters?\s+max)\b'
        ),
    ),
    LintTopic(
        name='naming case',
        expression=(
            r'\b(camelCase|snake_case|PascalCase|kebab-case|UPPER_CASE|UPPERCASE_SNAKE_CASE)\b'
        ),
    ),
    LintTopic(
        name='import ordering',
        expression=(
            r'\b(import\s+(order|ordering|sorted|sorting)|sort\s+imports|organize\s+imports)\b'
        ),
    ),
    LintTopic(name='quote style', expression=r'\b(single|double)\s+quotes?\b'),
    LintTopic(name='semicolons', expression=r'\bsemicolons?\b'),
    LintTopic(name='trailing whitespace', expression=r'\btrailing\s+(whitespace|commas?)\b'),
    LintTopic(
        name='formatter settings',
        expression=r'\b(prettier|black|gofmt|rustfmt|biome)\s+(config|settings|rules)\b',
    ),
)


def find_lint_problem(line: str) -> str | None:
    topic = next((topic for topic in LINT_TOPICS if topic.is_mentioned(line)), None)
    if topic is None:
        return None

    return f'mentions {topic.name}, which a formatter or linter enforces deterministically'


def find_reference_problem(line: str) -> str | None:
    reference = REFERENCE.search(line)
    if reference is None or any(cue in line.lower() for cue in REFERENCE_CUES):
        return None

    target = reference['path'] or reference['link']
    return f'references `{target}` without saying what it contains or when to read it'


def check_lines(entry: InstructionFile) -> list[Finding]:
    return [
        warning(f'{entry.name}:{number}: {problem}')
        for number, line in unfenced_lines(entry.text)
        for problem in (find_lint_problem(line), find_reference_problem(line))
        if problem is not None
    ]
