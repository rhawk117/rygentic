"""Rules for word choice and sentence patterns."""

import re

from rygentic_prosetool.rule import Rule, match_phrases, phrase_source

VOCABULARY = phrase_source(
    'delve',
    'delved',
    'delves',
    'delving',
    'tapestry',
    'tapestries',
    'intricate',
    'intricacies',
    'interplay',
    'garner',
    'garners',
    'garnered',
    'garnering',
    'underscore',
    'underscores',
    'underscored',
    'showcase',
    'showcases',
    'showcased',
    'foster',
    'fosters',
    'fostered',
    'enhance',
    'enhances',
    'enhanced',
    'enhancing',
    'crucial',
    'enduring',
    'additionally',
    'align with',
    'aligns with',
    'aligned with',
    'aligning with',
)
PARTICIPLES = phrase_source('emphasizing', 'fostering', 'showcasing', 'underscoring')
PRINT_LAYOUT = r'\s+(?:format|layout|mode|orientation|page)'
ITEM = r"[\w'-]+(?:\s[\w'-]+){0,3}"
TRIPLET = rf"(?<!,\s)\b{ITEM},\s{ITEM},?\s(?:and|or)\s[\w'-]+"

LANGUAGE_RULES = (
    Rule(
        rule_id='P07',
        name='AI vocabulary',
        category='language',
        pattern=re.compile(
            rf'(?i){VOCABULARY}|(?<!,\s){PARTICIPLES}|\blandscape\b(?!{PRINT_LAYOUT})'
        ),
    ),
    Rule(
        rule_id='P08',
        name='copula avoidance',
        category='language',
        pattern=match_phrases(
            'serves as',
            'stands as',
            'boasts',
            'boasting',
            'features a',
            'features an',
            'offers a',
            'offers an',
            'represents a',
            'represents an',
            'marks a',
            'marks an',
        ),
    ),
    Rule(
        rule_id='P09',
        name='negative parallelism or tailing negation',
        category='language',
        pattern=re.compile(
            r"(?i)\bnot\s+(?:just|only|merely)\b[^.!?]{0,80}?\b(?:but|it'?s|it\s+is)\b"
            r"|\bit'?s\s+not\s+(?:just\s+|merely\s+)?about\b"
            r"|\b(?:it|this|that)(?:'s\s+not|\s+is\s+not|\s+isn't)\s+[^.,;!?]{2,40}[.,;]"
            r"\s+(?:it|this|that)(?:'s|\s+is)\b"
            r"|\b(?:doesn't|don't|does\s+not|do\s+not|isn't|aren't)\s+(?:just|only|merely|simply)"
            r'\b[^.!?]{0,80}?[.,;]\s+(?:it|they|this|we|you)\b'
            r'|,\s+no\s+[a-z]+ing\b|,\s+no\s+[a-z-]+(?:\s+[a-z-]+)?[.!](?!\w)'
        ),
    ),
    Rule(
        rule_id='P10',
        name='repeated rule of three',
        category='language',
        pattern=re.compile(rf'(?is){TRIPLET}.*?{TRIPLET}'),
        advisory=True,
    ),
    Rule(
        rule_id='P12',
        name='chained false ranges',
        category='language',
        pattern=re.compile(
            r'(?i)\bfrom\s+[^.;]{3,60}?\s+to\s+[^.;,]{3,60},\s+(?:and\s+)?'
            r'from\s+[^.;]{3,60}?\s+to\b'
        ),
    ),
    Rule(
        rule_id='P13',
        name='subjectless fragment',
        category='language',
        pattern=re.compile(
            r'(?i)(?:^|(?<=[.!?]\s))No\s+[a-z-]+(?:\s+[a-z-]+)?\s+'
            r'(?:needed|required|necessary)\b'
        ),
    ),
)
