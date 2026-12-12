"""Checks the matcher of a hook group."""

import re
import warnings
from typing import TYPE_CHECKING

from msgspec import UNSET
from rygentic_core.findings import error, warning

from rygentic_hooktool.events import EVERY_TOOL_CALL_EVENTS, MATCHERLESS_EVENTS

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

    from rygentic_hooktool.validate.nodes import Group

CATCH_ALL_MATCHERS = frozenset({'', '*'})
EXACT_MATCHER = re.compile(r'[A-Za-z0-9_\- ,|]+')
NARROW_EXACT_MATCHER = re.compile(r'[A-Za-z0-9_|]+')
NARROW_EXACT_EVENTS = frozenset({'FileChanged', 'StopFailure'})
JAVASCRIPT_TO_PYTHON = (
    (re.compile(r'\(\?<(?![=!])'), '(?P<'),
    (re.compile(r'\\k<(\w+)>'), r'(?P=\1)'),
    (re.compile(r'\[\^\]'), r'[\\s\\S]'),
    (re.compile(r'\[\]'), '(?!)'),
)
TOLERATED_REGEX_ERRORS = (
    'bad escape',
    'incomplete escape',
    'look-behind requires',
    'invalid group reference',
    'redefinition of group name',
)


def python_pattern(matcher: str) -> str:
    pattern = matcher
    for javascript, python in JAVASCRIPT_TO_PYTHON:
        pattern = javascript.sub(python, pattern)

    return pattern


def is_exact(matcher: str, event: str) -> bool:
    exact = NARROW_EXACT_MATCHER if event in NARROW_EXACT_EVENTS else EXACT_MATCHER
    return matcher in CATCH_ALL_MATCHERS or exact.fullmatch(matcher) is not None


def find_regex_problem(matcher: str, event: str) -> str | None:
    if is_exact(matcher, event):
        return None

    try:
        with warnings.catch_warnings(action='ignore'):
            re.compile(python_pattern(matcher))
    except re.PatternError as problem:
        return None if problem.msg.startswith(TOLERATED_REGEX_ERRORS) else problem.msg

    return None


def check_matcher(group: Group) -> list[Finding]:
    matcher = group.matcher
    if matcher is UNSET:
        unmatched = warning(f'{group.where}: no matcher, so this runs on every tool call')
        return [unmatched] if group.event in EVERY_TOOL_CALL_EVENTS else []

    if group.event in MATCHERLESS_EVENTS:
        return [warning(f'{group.where}: matcher is ignored on {group.event}')]

    problem = find_regex_problem(matcher, group.event)
    if problem is None:
        return []

    message = f'matcher {matcher!r} is not a valid regular expression ({problem})'
    return [error(f'{group.where}: {message}')]
