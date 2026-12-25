"""A rule: one pattern that AI-generated prose overuses."""

import re
from dataclasses import dataclass
from typing import Literal

type Category = Literal['content', 'language', 'style', 'communication', 'filler']
type Scope = Literal['raw', 'links', 'block', 'document']


@dataclass(slots=True, kw_only=True, frozen=True)
class Rule:
    rule_id: str
    name: str
    category: Category
    pattern: re.Pattern[str]
    scope: Scope = 'block'
    advisory: bool = False


def phrase_source(*phrases: str) -> str:
    alternatives = '|'.join(map(re.escape, phrases)).replace(r'\ ', r'\s+')
    return rf'(?<!\w)(?:{alternatives})(?!\w)'


def match_phrases(*phrases: str) -> re.Pattern[str]:
    return re.compile(phrase_source(*phrases), re.IGNORECASE)
