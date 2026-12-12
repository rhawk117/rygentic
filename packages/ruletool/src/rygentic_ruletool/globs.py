"""Reads the globs of a rule the way Claude Code does, and reports the ones that misfire."""

import re
from itertools import accumulate
from typing import TYPE_CHECKING

from rygentic_core.findings import error, warning

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_core.findings import Finding

ALWAYS_ON_GLOBS = frozenset({'**', '**/*'})
MAX_EXPANDED_PATTERNS = 1000
BRACE_TOKEN = re.compile(r'\\.|[{},]', re.DOTALL)
BRACKET_TOKEN = re.compile(r'\\.|\[[!^]?+.[^\]]*\]|(?P<invalid>\[)', re.DOTALL)


def depth_change(token: re.Match[str]) -> int:
    return (token[0] == '{') - (token[0] == '}')


def split_outside_braces(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    for token in BRACE_TOKEN.finditer(text):
        depth = max(depth + depth_change(token), 0)
        if token[0] == ',' and depth == 0:
            parts.append(text[start : token.start()])
            start = token.end()

    return [*parts, text[start:]]


def find_closing_brace(pattern: str, opening: int) -> int | None:
    tokens = list(BRACE_TOKEN.finditer(pattern, opening))
    depths = accumulate(map(depth_change, tokens))
    return next(
        (token.start() for token, depth in zip(tokens, depths, strict=True) if depth == 0),
        None,
    )


def count_expanded(pattern: str) -> int:
    total = 1
    position = 0
    while position < len(pattern):
        char = pattern[position]
        closing = find_closing_brace(pattern, position) if char == '{' else None
        if closing is None:
            position += 2 if char == '\\' else 1
            continue

        alternatives = split_outside_braces(pattern[position + 1 : closing])
        total *= sum(map(count_expanded, alternatives))
        position = closing + 1

    return total


def find_scope_problem(pattern: str) -> Finding | None:
    if pattern not in ALWAYS_ON_GLOBS:
        return None

    return warning(
        f"paths '{pattern}' matches every file, so the rule loads on any file read; "
        'omit paths for an always-on rule, or keep short always-on text in CLAUDE.md'
    )


def find_bracket_problem(pattern: str) -> Finding | None:
    if not any(token['invalid'] for token in BRACKET_TOKEN.finditer(pattern)):
        return None

    return warning(
        f"paths '{pattern}' has a '[' that is not a valid bracket expression, "
        "so it matches nothing; escape a literal one as '\\['"
    )


def find_budget_problem(patterns: Sequence[str]) -> Finding | None:
    expanded = sum(count_expanded(pattern) for pattern in patterns if '{' in pattern)
    if expanded <= MAX_EXPANDED_PATTERNS:
        return None

    return error(
        f'paths expands to {expanded} patterns, over the budget of {MAX_EXPANDED_PATTERNS}; '
        'Claude Code uses a pattern that exceeds it unexpanded, and its literal braces match '
        'no files'
    )


def check_patterns(patterns: Sequence[str]) -> list[Finding]:
    problems = [
        *map(find_scope_problem, patterns),
        *map(find_bracket_problem, patterns),
        find_budget_problem(patterns),
    ]
    return [problem for problem in problems if problem is not None]
