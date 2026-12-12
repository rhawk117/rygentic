"""Rules for punctuation and formatting."""

import re

from rygentic_prosetool.rule import Rule

STYLE_RULES = (
    Rule(
        rule_id='P14',
        name='em or en dash',
        category='style',
        pattern=re.compile(r'[\u2014\u2013]|(?<=\s)--(?=\s)'),
    ),
    Rule(
        rule_id='P15',
        name='boldface overuse',
        category='style',
        pattern=re.compile(r'(?:\*\*[^*\n]+\*\*[^*\n]*){3,}'),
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
            r"|^#{1,6}\s+(?:[A-Z][\w'-]*\s+){3,}[A-Z][\w'-]*\s*$"
        ),
    ),
    Rule(
        rule_id='P18',
        name='emoji',
        category='style',
        pattern=re.compile(r'[\U0001f300-\U0001faff\u2600-\u27bf\u2b50\u2b55]'),
    ),
    Rule(
        rule_id='P19',
        name='curly double quotes',
        category='style',
        pattern=re.compile(r'[\u201c\u201d]'),
    ),
)
