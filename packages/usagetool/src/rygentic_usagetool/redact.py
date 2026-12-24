"""Masks likely secrets in text.

Every rule reads the original text and the found spans are merged, so no rule depends on another.
"""

import re
from dataclasses import dataclass
from itertools import chain
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

type Span = tuple[int, int]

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
SHELL_WORD = r"""
    (?: [^\s"';&|<>\\]++
      | " (?: [^"\\\n]++ | \\. )*+ "
      | ' [^'\n]*+ '
      | \\ .
      | [;&|] (?! [\s;&|] | [A-Za-z0-9_.-]{0,64}+ = )
    )++
"""
SECRET_PATTERNS = tuple(
    re.compile(pattern, re.VERBOSE | re.IGNORECASE)
    for pattern in (
        rf'{NAME} {SEPARATOR} {QUOTED_VALUE}',
        rf'{FLAG} {QUOTED_VALUE}',
        rf'{FLAG} (?! ["\'-] ) (?P<flag> {SHELL_WORD} )',
        rf"""{NAME} [ \t]*+ (?: := | => | = ) [ \t]*+ (?! \\? ["\'] )
             {NOT_QUOTED_LIST} (?P<shell> {SHELL_WORD} )""",
        rf"""{NAME} \\? ["\'] \]?+ [ \t]*+ [:=] [ \t]*+
             (?P<json> [^\s,{{}}\[\]"\'\\] [^\s,}}\]"\'\\]*+ )""",
        rf"""{NAME} [ \t]*+ : (?! = ) [ \t]*+
             (?! [|>] [-+0-9]*+ [ \t]*+ \r? \n )
             (?P<yaml> [^\s"\'\\] [^\n]*+ )""",
        rf"""{NAME} [ \t]*+ : [ \t]*+ [|>] [-+0-9]*+ [ \t]*+ \r? \n
             [ \t]++
             (?P<block> \S [^\n]*+ (?: \n (?: [ \t]++ \S [^\n]*+ | [ \t]*+ (?= \n ) ) )*+ )""",
        rf'{AUTHORIZATION} [a-z] [a-z0-9_-]*+ [ \t]++ (?P<credential> [A-Za-z0-9._~+/=-]{{8,}}+ )',
        rf"""{AUTHORIZATION} (?: digest | aws4-hmac-sha256 ) [ \t]++
             (?= [a-z]++ = ) (?P<parameters> [^\n]*+ )""",
        r'\b bearer [ \t]++ (?P<bearer> [A-Za-z0-9._~+/=-]{8,}+ )',
        r':// [^/\s:@"\']*+ : (?P<url> [^/\s"\'<>]+ ) @',
    )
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


def find_value_span(text: str, match: re.Match[str]) -> Span | None:
    group = match.lastgroup or 0
    start = match.start(group)
    end = start + len(match[group].rstrip())
    if end == start or text.startswith(MASK, start):
        return None

    return start, end


def find_spans(text: str, pattern: re.Pattern[str]) -> Iterator[Span]:
    spans = (find_value_span(text, match) for match in pattern.finditer(text))
    return filter(None, spans)


def find_item_spans(text: str) -> Iterator[Span]:
    for match in LIST_PATTERN.finditer(text):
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
    found = chain.from_iterable(find_spans(text, pattern) for pattern in SECRET_PATTERNS)
    spans = merge_spans(chain(found, find_item_spans(text)))
    kept_starts = [0, *(end for _, end in spans)]
    kept_ends = [*(start for start, _ in spans), len(text)]
    kept = (text[start:end] for start, end in zip(kept_starts, kept_ends, strict=True))
    return Redaction(text=MASK.join(kept), masked=len(spans))
