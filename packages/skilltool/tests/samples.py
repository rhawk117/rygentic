"""The skills and labeled requests a sample tuning run starts from."""

from rygentic_skilltool.tune.triggers.repository import TriggerEntry

SKILLS = (
    ('jira', 'Use for Jira work.'),
    ('pysymbols', 'Use for Python code questions.'),
    ('terraform', 'Use for infrastructure as code.'),
)
REQUESTS = (
    ('my ticket is stuck in the backlog', ('jira',)),
    ('move the sprint ticket to done', ('jira',)),
    ('groom the backlog before sprint planning', ('jira',)),
    ('which epic owns this ticket', ('jira',)),
    ('who calls this function in the module', ('pysymbols',)),
    ('list the callers of parse_config', ('pysymbols',)),
    ('where is this function defined', ('pysymbols',)),
    ('find callers of the module loader', ('pysymbols',)),
    ('plan shows a resource replacement', ('terraform',)),
    ('the state lock is stuck on apply', ('terraform',)),
    ('why does plan want to destroy the bucket', ('terraform',)),
    ('import an existing bucket into state', ('terraform',)),
    ('write a haiku about autumn', ()),
    ('what time is it in tokyo', ()),
)
TRIGGERS = tuple(TriggerEntry(request=request, skills=skills) for request, skills in REQUESTS)
