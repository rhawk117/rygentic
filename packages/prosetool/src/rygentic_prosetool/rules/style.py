"""Rules for punctuation and formatting."""

import re

from rygentic_prosetool.rule import Rule

MINOR_WORDS = r'(?:an?|and|as|at|by|for|from|in|of|on|or|the|to|via|with)'
FLAG = r'[\N{REGIONAL INDICATOR SYMBOL LETTER A}-\N{REGIONAL INDICATOR SYMBOL LETTER Z}]{2}'
SYMBOL = (
    r'[\N{CYCLONE}-\N{RIGHTWARDS PUSHING HAND}'
    r'\N{BLACK SUN WITH RAYS}-\N{DOUBLE CURLY LOOP}'
    r'\N{BLACK RIGHT-POINTING DOUBLE TRIANGLE}-\N{HOURGLASS WITH FLOWING SAND}'
    r'\N{WATCH}\N{HOURGLASS}\N{WHITE MEDIUM STAR}\N{HEAVY LARGE CIRCLE}]'
)

STYLE_RULES = (
    Rule(
        rule_id='P14',
        name='em or en dash',
        category='style',
        pattern=re.compile(
            r'[\N{EN DASH}\N{EM DASH}\N{HORIZONTAL BAR}]|(?<=\s)--(?=\s)|(?<=\w)--(?=\w)'
        ),
    ),
    Rule(
        rule_id='P15',
        name='boldface overuse',
        category='style',
        pattern=re.compile(r'(?:\*\*[^*]+\*\*[^*]*){3,}'),
    ),
    Rule(
        rule_id='P16',
        name='inline-header list item',
        category='style',
        pattern=re.compile(r'^\s*(?:[-*+]|\d+\.)\s+\*\*[^*\n]+?(?::\*\*|\*\*:)'),
    ),
    Rule(
        rule_id='P17',
        name='title case heading',
        category='style',
        pattern=re.compile(
            r'^#{1,6}\s+\S.*?\s(?:And|Or|Of|The|In|On|For|To|With|An?)\s+\S.*$'
            r'|^#{1,6}\s+(?:\d+[.)]\s+)?'
            rf"(?:[A-Z][\w'-]*:?\s+(?:{MINOR_WORDS}\s+)*){{3,}}[A-Z][\w'-]*\s*$"
        ),
    ),
    Rule(
        rule_id='P18',
        name='emoji',
        category='style',
        pattern=re.compile(rf'{FLAG}|{SYMBOL}'),
    ),
    Rule(
        rule_id='P19',
        name='curly double quotes',
        category='style',
        pattern=re.compile(r'[\N{LEFT DOUBLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}]'),
    ),
)
