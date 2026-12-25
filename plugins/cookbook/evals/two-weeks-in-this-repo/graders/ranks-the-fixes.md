---
type: llm
---

PASS if the first fix proposed is about having the database running before the tests (for example a line in CLAUDE.md, a setup step or a hook that runs `docker compose up -d db`), it comes with numbers from the sessions, and it is offered for approval.
FAIL if another fix comes first, if the fix has no number behind it, or if the answer says that a fix was already applied.
