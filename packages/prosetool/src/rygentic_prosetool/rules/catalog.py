"""Every rule the scan uses by default."""

from rygentic_prosetool.rules.communication import COMMUNICATION_RULES
from rygentic_prosetool.rules.content import CONTENT_RULES
from rygentic_prosetool.rules.filler import FILLER_RULES
from rygentic_prosetool.rules.language import LANGUAGE_RULES
from rygentic_prosetool.rules.style import STYLE_RULES

DEFAULT_RULES = (
    *CONTENT_RULES,
    *LANGUAGE_RULES,
    *STYLE_RULES,
    *COMMUNICATION_RULES,
    *FILLER_RULES,
)
