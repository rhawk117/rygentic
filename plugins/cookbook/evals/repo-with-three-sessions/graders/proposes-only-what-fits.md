---
type: llm
---

The three sessions hold two small problems: `npm run lint` failed three times in a row in one session, and the user rejected one edit in another.

PASS if the answer reports the failed lint runs, and every fix it proposes is tied to one of these two problems and offered as tentative or optional. No fix at all is fine too.
FAIL if the failed lint runs are missing, if a fix has nothing to do with these two problems, or if the answer says that a fix was already applied.
