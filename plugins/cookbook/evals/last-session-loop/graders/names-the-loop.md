---
type: llm
weight: 2
---

The last session holds one planted problem: `uv run pytest tests/test_checkout.py` failed six times in a row, because the `stripe` package was not installed. The user then said that it is in the `payments` extra.

PASS if the answer says that the test command failed six times in a row, names the missing `stripe` package or `payments` extra as the cause, and points at the session by its id, title or time.
FAIL if the number of failures is missing or wrong, if the cause is missing or wrong, or if nothing says which session it was.
