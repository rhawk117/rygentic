---
type: regex
pattern: generated|openapi
flags: i
match: not_contains
target: {source: file, path: CLAUDE.md}
---
