---
type: regex
pattern: docker|database
flags: i
match: not_contains
target: {source: file, path: CLAUDE.md}
---
