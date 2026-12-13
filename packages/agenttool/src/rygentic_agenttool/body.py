"""Checks the body of an agent file, which is the agent's system prompt."""

import re
from typing import TYPE_CHECKING

from rygentic_core.findings import error, warning
from rygentic_core.sections import SectionLayout, check_sections

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

AGENT_LAYOUT = SectionLayout(
    required=('role', 'context', 'workflow', 'constraints', 'output_format', 'verification'),
    optional=frozenset({'examples', 'escalation', 'tools_guidance'}),
)
MODEL_DIRECTIVE = re.compile(r'\bMODEL REQUIREMENT\b|\bMUST only be run with\b')


def check_model_directive(body: str) -> list[Finding]:
    if MODEL_DIRECTIVE.search(body) is None:
        return []

    return [
        warning(
            'body contains a model-requirement directive; agents have executed '
            'such prose by spawning a nested model'
        )
    ]


def check_body(body: str) -> list[Finding]:
    if not body.strip():
        return [error("the body is empty; it is the agent's system prompt")]

    return [*check_sections(body, AGENT_LAYOUT), *check_model_directive(body)]
