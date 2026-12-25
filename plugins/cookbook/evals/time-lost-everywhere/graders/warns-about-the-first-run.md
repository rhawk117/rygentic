---
type: llm
focus: trace
weight: 0.5
arm: with-only
---

PASS if the assistant says, in a message of its own before it collects the data, that the first run over all projects can take a few minutes.
FAIL if only the skill text says it, or if the assistant never says it.
