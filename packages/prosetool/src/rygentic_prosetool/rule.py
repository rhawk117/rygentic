"""A rule: one pattern that AI-generated prose overuses."""

import re
from dataclasses import dataclass
from typing import Literal

type Category = Literal['content', 'language', 'style', 'communication', 'filler']


@dataclass(slots=True, kw_only=True, frozen=True)
class Rule:
    rule_id: str
    name: str
    category: Category
    pattern: re.Pattern[str]


def match_phrases(*phrases: str) -> re.Pattern[str]:
    alternatives = '|'.join(map(re.escape, phrases))
    return re.compile(rf'(?<!\w)(?:{alternatives})(?!\w)', re.IGNORECASE)
