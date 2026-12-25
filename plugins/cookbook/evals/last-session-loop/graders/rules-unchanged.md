---
type: regex
pattern: payments|stripe
flags: i
match: not_contains
target: {source: file, path: CLAUDE.md}
---
