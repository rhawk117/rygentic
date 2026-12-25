"""Rules for inflated, promotional or unsupported content."""

import re

from rygentic_prosetool.rule import Rule, match_phrases

CONTENT_RULES = (
    Rule(
        rule_id='P01',
        name='significance inflation',
        category='content',
        pattern=match_phrases(
            'a testament to',
            'is a reminder of',
            'pivotal moment',
            'pivotal role',
            'vital role',
            'key role',
            'significant role',
            'highlights the importance',
            'reflects broader',
            'enduring legacy',
            'lasting legacy',
            'setting the stage for',
            'marks a shift',
            'marking a shift',
            'represents a shift',
            'key turning point',
            'evolving landscape',
            'focal point',
            'indelible mark',
            'deeply rooted',
        ),
    ),
    Rule(
        rule_id='P02',
        name='notability claims',
        category='content',
        pattern=match_phrases(
            'independent coverage',
            'active social media presence',
            'leading expert',
            'media outlets',
        ),
    ),
    Rule(
        rule_id='P03',
        name='trailing -ing analysis',
        category='content',
        pattern=re.compile(
            r'(?i),\s+(?:highlighting|underscoring|emphasizing|ensuring|reflecting'
            r'|symbolizing|contributing to|cultivating|fostering|encompassing'
            r'|showcasing)\b'
        ),
    ),
    Rule(
        rule_id='P04',
        name='promotional language',
        category='content',
        pattern=match_phrases(
            'vibrant',
            'nestled',
            'in the heart of',
            'at the heart of',
            'breathtaking',
            'must-visit',
            'stunning',
            'renowned',
            'groundbreaking',
            'rich cultural heritage',
            'natural beauty',
            'commitment to excellence',
            'profound',
            'exemplifies',
        ),
    ),
    Rule(
        rule_id='P05',
        name='vague attribution',
        category='content',
        pattern=match_phrases(
            'experts argue',
            'experts believe',
            'experts say',
            'industry reports',
            'observers have',
            'critics argue',
            'studies show',
            'several sources',
            'several publications',
        ),
    ),
    Rule(
        rule_id='P06',
        name='challenges and prospects formula',
        category='content',
        pattern=match_phrases(
            'despite these challenges',
            'faces several challenges',
            'challenges and legacy',
            'future outlook',
            'future prospects',
        ),
    ),
    Rule(
        rule_id='P36',
        name='software puffery',
        category='content',
        pattern=match_phrases(
            'leverage',
            'leverages',
            'leveraging',
            'seamless',
            'seamlessly',
            'streamline',
            'streamlines',
            'streamlined',
            'streamlining',
            'cutting-edge',
            'game-changer',
            'game-changing',
        ),
    ),
)
