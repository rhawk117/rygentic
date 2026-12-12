"""Rules for filler phrases and hedging."""

import re

from rygentic_prosetool.rule import Rule, match_phrases

FILLER_RULES = (
    Rule(
        rule_id='P23',
        name='filler phrase',
        category='filler',
        pattern=match_phrases(
            'in order to',
            'due to the fact that',
            'at this point in time',
            'in the event that',
            'has the ability to',
            'it is important to note',
            "it's important to note",
            'it is worth noting',
            "it's worth noting",
        ),
    ),
    Rule(
        rule_id='P24',
        name='stacked hedging',
        category='filler',
        pattern=re.compile(
            r'(?i)\b(?:could|might|may)\s+(?:potentially|possibly|perhaps)\b'
            r'|\bpotentially\s+possibly\b|\bit could be argued\b'
        ),
    ),
    Rule(
        rule_id='P25',
        name='generic positive conclusion',
        category='filler',
        pattern=match_phrases(
            'the future looks bright',
            'exciting times',
            'step in the right direction',
            'journey toward excellence',
            'the possibilities are endless',
        ),
    ),
)
