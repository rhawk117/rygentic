---
type: llm
weight: 2
---

There are four projects: infra, billing, docs-site and shop. The biggest loss of time is planted in infra: `terraform plan` failed five times in a row in each of 6 sessions, because a CI run held the state lock. That took about 147 minutes. The many rejected edits in docs-site and the many edits of one file in billing took far less time.

PASS if the answer puts `terraform plan` in infra first, gives its time (about two and a half hours in total, or 25 minutes in each session) and names the state lock as the cause.
FAIL if another project or problem comes first, if no time is given, or if the state lock is missing.
