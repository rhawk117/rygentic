"""Rules for text that talks to the reader like a chatbot."""

import re

from rygentic_prosetool.rule import Rule, match_phrases

COMMUNICATION_RULES = (
    Rule(
        rule_id='P20',
        name='chatbot correspondence',
        category='communication',
        pattern=match_phrases(
            'I hope this helps',
            'of course!',
            'certainly!',
            'would you like me to',
            'want me to',
            'let me know if',
            'should I continue',
            'feel free to ask',
            'here is an overview',
            'here is a summary',
            "here's a breakdown",
        ),
    ),
    Rule(
        rule_id='P21',
        name='cutoff disclaimer or speculative gap-fill',
        category='communication',
        pattern=match_phrases(
            'as of my last',
            'my last training',
            'my knowledge cutoff',
            'while specific details are',
            'based on available information',
            'not publicly available',
            'maintains a low profile',
            'keeps personal details private',
            'stay out of the spotlight',
            'it is believed that',
            'likely grew up',
            'not extensively documented',
        ),
    ),
    Rule(
        rule_id='P22',
        name='sycophantic tone',
        category='communication',
        pattern=match_phrases(
            'great question',
            'absolutely right',
            'excellent point',
            'what a great',
        ),
    ),
    Rule(
        rule_id='P27',
        name='persuasive authority trope',
        category='communication',
        pattern=match_phrases(
            'the real question is',
            'at its core',
            'what really matters',
            'the deeper issue',
            'the heart of the matter',
            'in reality',
        ),
    ),
    Rule(
        rule_id='P28',
        name='signposting',
        category='communication',
        pattern=match_phrases(
            "let's dive in",
            "let's dive into",
            "let's explore",
            "let's break this down",
            "let's break it down",
            "here's what you need to know",
            "now let's look at",
            'without further ado',
            "let's take a closer look",
        ),
    ),
    Rule(
        rule_id='P33',
        name='rhetorical opener',
        category='communication',
        pattern=re.compile(
            r"(?:^|(?<=[.!?] ))(?:Honestly\?|Look,|Real talk[.:,]|Let's be honest[.,]"
            r"|Here's the thing[.:,]|The thing is,)"
        ),
    ),
)
