---
type: llm
weight: 2
---

Planted: in the two weeks before the rule, `python` was called without `uv run` in 8 of 9 sessions, and all 16 of those calls failed. In the two weeks after it there are 3 sessions, and none has such a call.

PASS if the answer says that these failed `python` calls happened before the rule (in 8 sessions, or 16 calls) and that there are none after it.
FAIL if one side of the comparison is missing, or if a number is wrong.
