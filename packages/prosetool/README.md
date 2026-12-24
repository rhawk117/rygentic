# Rygentic Prosetool

Reports the signs of AI-generated prose that a pattern can find in Markdown or plain text: puffery,
overused words, dashes, chatbot phrases, filler and formulaic formatting. It also compares a rewrite
with its source and lists the facts that were added or dropped.

```text
uv run rygentic-prosetool scan README.md docs/guide.md
uv run rygentic-prosetool scan < draft.txt
uv run rygentic-prosetool compare README.md - < draft.md
```

## Scan

`scan [PATH...]` prints one JSON object with a `documents` list. Each document has:

| Field | Meaning |
| :- | :- |
| `source` | The path, or `<stdin>` |
| `words` | Words in the scanned prose |
| `hits_per_1000_words` | Hits for the length, to compare drafts of the same text |
| `rule_counts` | Hits for each rule |
| `clusters` | Paragraphs where several rules matched, by first line |
| `hits` | Each match with its rule, category, line, column, paragraph, excerpt and `advisory` |

A cluster is the signal. One hit is a question, and no hits does not mean that a person wrote the
text. An advisory hit never counts toward a cluster.

Frontmatter, fenced and indented code, block quotes, HTML comments, inline code, link targets, bare
URLs and text in double quotes are not scanned. The rule for chatbot leftovers (P34) is the exception:
it also reads link targets and URLs.

| Option | Meaning |
| :- | :- |
| `--cluster-threshold N` | Rules that must match in one paragraph to make a cluster (default 3) |
| `--fail-over N` | Exit 1 when the documents have more than N clusters |
| `--forbid RULE` | Exit 1 when this rule matches anywhere; can be repeated |

## Compare

`compare BEFORE AFTER` prints one JSON object with two lists, `added` and `dropped`. Each entry has a
`kind`, a `value` and a `line`. One of the two paths can be `-` for stdin.

| Kind | Compared | Exit 1 when |
| :- | :- | :- |
| `number` | Digits, and zero to twelve in words | Added |
| `name` | Capitalized words, except a plain word that opens a sentence | Added |
| `link`, `quote`, `code` | The link target, or the text inside the marks | Added or dropped |
| `block` | Frontmatter, code blocks, block quotes and HTML comments | Added or dropped |

It cannot see an invented claim that has no number or name.

Exit code 2 means that an input could not be read, or that stdin was given twice.
