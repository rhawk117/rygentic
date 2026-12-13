# Rygentic Prosetool

Reports the signs of AI-generated prose that a pattern can find in Markdown or plain text: puffery,
overused words, dashes, chatbot phrases, filler and formulaic formatting.

```text
uv run rygentic-prosetool scan README.md docs/guide.md
uv run rygentic-prosetool scan < draft.txt
```

`scan [PATH...]` prints one JSON object with a `documents` list. Each document has:

| Field | Meaning |
| :- | :- |
| `source` | The path, or `<stdin>` |
| `words` | Words in the scanned prose |
| `hits_per_1000_words` | Hits for the length, to compare drafts of the same text |
| `rule_counts` | Hits for each rule |
| `clusters` | Paragraphs where several rules matched, by first line |
| `hits` | Each match with its rule, category, line, column, paragraph and excerpt |

A cluster is the signal. One hit is a question, and no hits does not mean that a person wrote the
text. Frontmatter, fenced code, block quotes, inline code, link targets and text in double quotes are
not scanned.

| Option | Meaning |
| :- | :- |
| `--cluster-threshold N` | Rules that must match in one paragraph to make a cluster (default 3) |
| `--fail-over N` | Exit 1 when the documents have more than N clusters |

Exit code 2 means that an input could not be read.
