"""Rules for text that talks to the reader like a chatbot."""

import re

from rygentic_prosetool.rule import Rule, match_phrases

SHORT_SENTENCE = r"[A-Z][\w'-]*(?:,?\s+[\w'-]+){0,5}[.!?]"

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
        rule_id='P29',
        name='fragmented header',
        category='communication',
        pattern=re.compile(
            r"(?m)^#{1,6}\s+\S[^\n]*\n{1,2}[A-Z][\w'-]*(?:,? [\w'-]+){0,4}[.!]\n\n(?=[A-Z])"
        ),
        scope='document',
    ),
    Rule(
        rule_id='P30',
        name='diff-anchored writing',
        category='communication',
        pattern=re.compile(
            r'(?i)\b(?:was|were|has\s+been|have\s+been)\s+'
            r'(?:added|introduced|refactored|updated|changed|rewritten)\s+to\s+'
            r'(?:replace|support|fix|use|handle|address|avoid|improve|allow)\b'
            r'|\b(?:replac(?:es?|ing)|instead\s+of|unlike)\s+the\s+(?:previous|old|former)\s+'
            r'(?:approach|implementation|version|behaviou?r|method|logic|code|way)\b'
            r'|\bprevious\s+approach\b|\bnow\s+uses?\b'
        ),
    ),
    Rule(
        rule_id='P31',
        name='staccato drama',
        category='communication',
        pattern=re.compile(
            rf'(?:^|(?<=[.!?]\s)){SHORT_SENTENCE}(?:\s+{SHORT_SENTENCE}){{2,}}(?!\S)'
            r'|(?:^|(?<=[.!?]\s))No\s[^.!?]{2,50}[.!?]\s+No\s[^.!?]{2,50}[.!?]'
        ),
    ),
    Rule(
        rule_id='P32',
        name='aphorism formula',
        category='communication',
        pattern=re.compile(
            r'(?i)\b(?:is|are)\s+the\s+(?:language|currency|architecture|grammar|soul|heartbeat'
            r'|backbone|cornerstone|bedrock|lifeblood)\s+of\b'
            r'|\bbecomes?\s+a\s+(?:trap|prison|weapon|mirror|crutch)\b'
            r"|\b(?:is\s+not|isn't)\s+an?\s+[\w-]+,?\s+but\s+an?\b"
        ),
    ),
    Rule(
        rule_id='P34',
        name='chatbot leftover',
        category='communication',
        pattern=re.compile(
            r'(?i)\bas\s+an?\s+(?:AI|large)\s+(?:language\s+)?(?:model|assistant)\b'
            r'|\[(?:your|insert)[ _-][^\]\n]{1,40}\](?![(\[:])'
            r'|\b20\d\d-XX-XX\b|\b(?:INSERT|PASTE)_\w*(?:URL|HERE)\w*'
            r'|\boaicite\b|\bcontentReference\b|\boai_citation\b|\bgrok_card\b'
            r'|turn\d+(?:search|view|news|image|file|fetch)\d+'
            r'|\N{LEFT BLACK LENTICULAR BRACKET}\d+\N{DAGGER}|\[cite(?:_start\]|:)'
            r'|\butm_source=(?:chatgpt\.com|openai|copilot\.com)|\breferrer=grok\.com'
        ),
        scope='links',
    ),
    Rule(
        rule_id='P33',
        name='rhetorical opener',
        category='communication',
        pattern=re.compile(
            r"(?:^|(?<=[.!?]\s))(?:Honestly\?|Look,|Real talk[.:,]|Let's be honest[.,]"
            r"|Here's the thing[.:,]|The thing is,)"
        ),
    ),
)
