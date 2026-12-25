---
type: llm
---

PASS if the answer proposes one to three fixes, at least one of them would have prevented the failed test runs (for example a line in CLAUDE.md that says to run `uv sync --extra payments`, or a setup step that does it), and the fixes are offered for approval.
FAIL if there is no fix, if no fix is about the missing `payments` extra, if there are more than three fixes, or if the answer says that a fix was already applied.
