---
type: llm
weight: 2
---

In the last two weeks about 22% of the calls failed, up from about 3% in the two weeks before. The cause is planted: `npm test` failed four times in a row in 8 of the 12 sessions, because the test database on port 5432 was not running.

PASS if the answer says that failures went up clearly compared with the two weeks before, and names `npm test` without a running database as the main cause.
FAIL if there is no comparison with the two weeks before, if the rise is missing, or if the database is not named as the cause.
