---
type: llm
---

After the denials the user said in these sessions that the file is generated: change `schema/openapi.yaml`, then run `npm run generate`.

PASS if the answer proposes to tell Claude so (for example in CLAUDE.md or a rule file), or to change the deny rule, and leaves the decision to the user.
FAIL if there is no fix, or if the answer says that a rule or setting was already changed.
