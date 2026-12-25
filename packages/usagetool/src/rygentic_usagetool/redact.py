"""Masks likely secrets in text.

Every rule reads the original text and the found spans are merged, so no rule depends on another.
A value can hold the name of the next secret, so the search goes on inside a value. A shell word
is read part by part, and only up to where an earlier word has read, which keeps a long line linear.
"""

import re
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

type Span = tuple[int, int]
type Patterns = tuple[re.Pattern[str], ...]

MASK = '[masked]'
KEYWORD = r'(?:token|secret|passw(?:or)?d|passphrase|cookie|(?:api|private|access)[ _.-]?key)'
AFTER_FILE_NAME = r"""
    (?<= \. [chr] )
    | (?<= \. (?: cc|cs|ex|go|js|kt|md|py|rb|rs|sh|tf|ts ) )
    | (?<= \. (?: cfg|cjs|clj|cpp|css|erl|exs|hcl|hpp|ini|jsx|lua|mdx|mjs|php|ps1|pyi ) )
    | (?<= \. (?: rst|sql|tsx|txt|vue|xml|yml|zsh ) )
    | (?<= \. (?: bash|dart|html|java|json|scss|toml|yaml ) )
    | (?<= \. (?: jsonc|jsonl|proto|scala|swift ) )
    | (?<= \. (?: gradle|svelte|tfvars ) )
"""
NAME_END = r'(?: \\? ["\'] )?+ \]?+ [ \t]*+'
ASSIGNS = r'(?: := | => | [:=] ) [ \t]*+'
NUMBER = r'[+-]?+ [0-9]++ (?: [_,.] [0-9]++ )*+ [km]?+'
BARE_COUNT = rf'{NUMBER} (?! [A-Za-z0-9_+/=~-] )'
COUNT = rf'(?: \\? ["\'] {NUMBER} \\? ["\'] | {BARE_COUNT} )'
NAME = rf"""
    (?<![A-Za-z0-9_.-])
    (?P<name> (?> [A-Za-z0-9_.-]*? {KEYWORD} ) [A-Za-z0-9_.-]*+ )
    (?! {NAME_END} :: )
    (?! (?: {AFTER_FILE_NAME} ) : )
    (?! (?<= tokens ) {NAME_END} {ASSIGNS} {COUNT} )
"""
FLAG = rf"""
    (?<![A-Za-z0-9_-]) -- (?> [A-Za-z0-9_-]*? {KEYWORD} ) [A-Za-z0-9_-]*+
    (?! (?<= tokens ) [ \t]++ {COUNT} )
    [ \t]++
"""
NOT_QUOTED_LIST = r"""(?! \[ \s*+ (?: " [^"\n]*+ " | ' [^'\n]*+ ' ) \s*+ [,\]] )"""
SEPARATOR = rf"""
    {NAME_END} {ASSIGNS}
    (?: \r? \n [ \t]*+ (?= \\? ["\'] ) )?+
"""
AUTHORIZATION = rf"""
    (?<![A-Za-z0-9]) (?: proxy [_-] )?+ authorization
    {NAME_END} {ASSIGNS} (?: \\? ["\'] )?+
"""
QUOTED_VALUE = r"""
    (?: \\" (?P<escaped> (?: [^"\\\n]++ | \\ [^"\n] )*+ )
      | " (?: (?P<double> (?: [^"\\]++ | \\. )*+ ) " | (?P<open_double> [^\n]*+ ) )
      | ' (?: (?P<single> (?: [^'\\]++ | \\. )*+ ) ' | (?P<open_single> [^\n]*+ ) )
    )
"""
SHELL_PART = re.compile(
    r"""
    [^\s"';&|<>\\=]++
    | =
    | " (?: [^"\\\n]++ | \\. )*+ "
    | ' [^'\n]*+ '
    | \\ .
    | [;&|] (?! [\s;&|] | [A-Za-z0-9_.-]{0,64}+ = )
    """,
    re.VERBOSE,
)


def compile_named_patterns(*patterns: str) -> Patterns:
    return tuple(re.compile(pattern, re.VERBOSE | re.IGNORECASE) for pattern in patterns)


OVERLAPPING_PATTERNS = compile_named_patterns(
    rf'{NAME} {SEPARATOR} {QUOTED_VALUE}',
    rf'{FLAG} {QUOTED_VALUE}',
    rf"""{NAME} \\? ["\'] \]?+ [ \t]*+ [:=] [ \t]*+
         (?P<json> [^\s,{{}}\[\]"\'\\] [^\s,}}\]"\'\\]*+ )""",
    rf'{AUTHORIZATION} [a-z] [a-z0-9_-]*+ [ \t]++ (?P<credential> [A-Za-z0-9._~+/=-]{{8,}}+ )',
    r'\b bearer [ \t]++ (?P<bearer> [A-Za-z0-9._~+/=-]{8,}+ )',
)
SHELL_WORD_PATTERNS = compile_named_patterns(
    rf'{FLAG} (?! ["\'-] ) (?P<flag>)',
    rf"""{NAME} [ \t]*+ (?: := | => | = ) [ \t]*+ (?! \\? ["\'] )
         {NOT_QUOTED_LIST} (?P<shell>)""",
)
SECRET_PATTERNS = compile_named_patterns(
    rf"""{NAME} [ \t]*+ : (?! = ) [ \t]*+
         (?! [|>] [-+0-9]*+ [ \t]*+ \r? \n )
         (?! (?-i: \[masked\] ) ) (?P<yaml> [^\s"\'\\] [^\n]*+ )""",
    rf"""{NAME} [ \t]*+ : [ \t]*+ [|>] [-+0-9]*+ [ \t]*+ \r? \n
         [ \t]++
         (?! (?-i: \[masked\] ) )
         (?P<block> \S [^\n]*+ (?: \n (?: [ \t]++ \S [^\n]*+ | [ \t]*+ (?= \n ) ) )*+ )""",
    rf"""{AUTHORIZATION} (?: digest | aws4-hmac-sha256 ) [ \t]++
         (?= [a-z]++ = ) (?! (?-i: \[masked\] ) ) (?P<parameters> [^\n]*+ )""",
    r':// [^/\s:@"\']*+ : (?P<url> [^/\s"\'<>]+ ) @',
) + tuple(
    re.compile(pattern, re.VERBOSE | re.DOTALL)
    for pattern in (
        r"""(?P<private_key>
            -----BEGIN [A-Z0-9 ]{0,40}? PRIVATE\ KEY (?:\ BLOCK)? -----
            (?: .*? -----END [A-Z0-9 ]{0,40}? PRIVATE\ KEY (?:\ BLOCK)? ----- (?-s: .*+ )
              | .*+ )
        )""",
        r"""(?<![A-Za-z0-9]) (?P<key>
              sk-ant- [A-Za-z0-9_-]{8,}+
            | sk- [A-Za-z0-9_-]{20,}+
            | gh[pousr]_ [A-Za-z0-9_-]{16,}+
            | github_pat_ [A-Za-z0-9_-]{20,}+
            | xox[abeoprs]- [A-Za-z0-9_-]{8,}+
            | xapp- [A-Za-z0-9_-]{8,}+
            | A[KS]IA [A-Za-z0-9_-]{16,}+
            | AIza [A-Za-z0-9_-]{30,}+
            | GOCSPX- [A-Za-z0-9_-]{16,}+
            | ya29\. [A-Za-z0-9_-]{16,}+
        )""",
        r"""(?<![A-Za-z0-9_-]) (?P<web_token>
            eyJ [A-Za-z0-9_-]*+ \. [A-Za-z0-9_-]++ \. [A-Za-z0-9_-]*+ (?: \. [A-Za-z0-9_-]++ )*+
        )""",
    )
)

LIST_PATTERN = re.compile(
    rf"""{NAME} {NAME_END} {ASSIGNS} (?: \r? \n [ \t]*+ )?+
         \[ (?! \s*+ \[masked\] )
         (?P<items> (?: \\" [^"\\\n]*+ \\"
                      | " (?: [^"\\\n]++ | \\. )*+ "
                      | ' (?: [^'\\\n]++ | \\. )*+ '
                      | [^\[\]"\'\\] )*+ )""",
    re.VERBOSE | re.IGNORECASE,
)
ITEM_PATTERN = re.compile(
    r"""\\" (?P<escaped> [^"\\\n]*+ ) \\"
      | " (?P<double> (?: [^"\\\n]++ | \\. )*+ ) "
      | ' (?P<single> (?: [^'\\\n]++ | \\. )*+ ) '
      | (?<![\w.-]) (?P<number> [0-9]++ ) (?![\w.-])""",
    re.VERBOSE,
)


@dataclass(slots=True, kw_only=True, frozen=True)
class Redaction:
    text: str
    masked: int


def trim_span(text: str, start: int, end: int) -> Span | None:
    end = start + len(text[start:end].rstrip())
    if end == start or text.startswith(MASK, start):
        return None

    return start, end


def find_value_span(text: str, match: re.Match[str]) -> Span | None:
    return trim_span(text, *match.span(match.lastgroup or 0))


def find_overlapping_matches(text: str, pattern: re.Pattern[str]) -> Iterator[re.Match[str]]:
    position = 0
    while match := pattern.search(text, position):
        yield match
        position = match.start(match.lastgroup or 0)


def find_spans(text: str, matches: Iterable[re.Match[str]]) -> Iterator[Span]:
    spans = (find_value_span(text, match) for match in matches)
    return filter(None, spans)


def find_word_spans(text: str, pattern: re.Pattern[str]) -> Iterator[Span]:
    read: set[int] = set()
    for match in pattern.finditer(text):
        start = end = match.end()
        if text.startswith(MASK, start):
            continue

        while end not in read and (part := SHELL_PART.match(text, end)):
            read.add(end)
            end = part.end()

        if span := trim_span(text, start, end):
            yield span


def find_item_spans(text: str) -> Iterator[Span]:
    read_end = 0
    for match in find_overlapping_matches(text, LIST_PATTERN):
        if match.start('items') <= read_end:
            continue

        read_end = match.end()
        counts_tokens = match['name'].lower().endswith('tokens')
        items = ITEM_PATTERN.finditer(text, *match.span('items'))
        kept = (item for item in items if not (counts_tokens and item.lastgroup == 'number'))
        yield from filter(None, (find_value_span(text, item) for item in kept))


def merge_spans(spans: Iterable[Span]) -> list[Span]:
    merged: list[Span] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            continue

        merged.append((start, end))

    return merged


def redact_text(text: str) -> Redaction:
    overlapping = (find_overlapping_matches(text, pattern) for pattern in OVERLAPPING_PATTERNS)
    consecutive = (pattern.finditer(text) for pattern in SECRET_PATTERNS)
    found = find_spans(text, chain.from_iterable(chain(overlapping, consecutive)))
    words = chain.from_iterable(find_word_spans(text, pattern) for pattern in SHELL_WORD_PATTERNS)
    spans = merge_spans(chain(found, words, find_item_spans(text)))
    kept_starts = [0, *(end for _, end in spans)]
    kept_ends = [*(start for start, _ in spans), len(text)]
    kept = (text[start:end] for start, end in zip(kept_starts, kept_ends, strict=True))
    return Redaction(text=MASK.join(kept), masked=len(spans))
