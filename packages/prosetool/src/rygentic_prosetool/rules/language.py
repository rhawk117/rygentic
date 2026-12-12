"""Rules for word choice and sentence patterns."""

import re

from rygentic_prosetool.rule import Rule, match_phrases

LANGUAGE_RULES = (
    Rule(
        rule_id='P07',
        name='AI vocabulary',
        category='language',
        pattern=match_phrases(
            'delve',
            'delves',
            'delving',
            'tapestry',
            'intricate',
            'intricacies',
            'interplay',
            'garner',
            'garnered',
            'underscore',
            'underscores',
            'underscored',
            'showcase',
            'showcases',
            'showcased',
            'foster',
            'fosters',
            'enhance',
            'enhances',
            'crucial',
            'enduring',
            'additionally',
            'align with',
            'aligns with',
        ),
    ),
    Rule(
        rule_id='P08',
        name='copula avoidance',
        category='language',
        pattern=match_phrases('serves as', 'stands as', 'boasts', 'boasting'),
    ),
    Rule(
        rule_id='P09',
        name='negative parallelism or tailing negation',
        category='language',
        pattern=re.compile(
            r"(?i)\bnot (?:just|only|merely)\b[^.!?\n]{0,80}?\b(?:but|it'?s|it is)\b"
            r"|\bit'?s not (?:just |merely )?about\b"
            r'|,\s+no\s+[a-z]+ing\b'
        ),
    ),
    Rule(
        rule_id='P13',
        name='subjectless fragment',
        category='language',
        pattern=re.compile(
            r'(?i)(?:^|(?<=[.!?] ))No [a-z-]+(?: [a-z-]+)? '
            r'(?:needed|required|necessary)\b'
        ),
    ),
)
