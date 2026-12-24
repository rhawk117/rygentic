# Detection guidance

Read this before acting on detector hits or deciding that a passage needs rewriting. A clean human writer can hit several patterns without any AI involvement, so the job is to find clusters, not to delete every match.

## Reading the detector report

`rygentic-prosetool scan` prints one JSON object with a `documents` list. Each document has:

| Field | Meaning |
| --- | --- |
| `source` | The path scanned, or `<stdin>` |
| `words` | Words in scanned prose (secondhand text excluded) |
| `hits_per_1000_words` | All hits normalized by length; compare drafts of the same text, not different texts |
| `rule_counts` | Hits per pattern ID |
| `clusters` | Paragraphs where at least `--cluster-threshold` distinct rules fired (default 3): `paragraph`, the line it starts on, and `rule_ids` |
| `hits` | Every match with `rule_id`, `name`, `category`, `line`, `column`, `paragraph`, `excerpt`, and `advisory` |

Exit codes: 0 clean or no gate set, 1 when clustered paragraphs exceed `--fail-over N` or a rule named by `--forbid` matches anywhere, 2 when an input can't be read.

How to weigh it:

- A cluster is the signal. Three or more distinct patterns in one paragraph almost always means a rewrite.
- An isolated hit is a question, not a verdict. Check it against the false-positive list below before touching it.
- Repeated hits of one rule (eight P07s, no other rules) usually mean a writer's tic or a domain where the word is literal ("crucial" in a medical note). Look before rewriting.
- An advisory hit (P10) never counts toward a cluster. It points at a paragraph to read, nothing more.
- Zero hits does not mean human. The detector only covers mechanical patterns. P11 and passive voice under P13 always need a read, and so do the phrases the reference files list under "Read for".
- Never report a percentage or an "AI likelihood". The detector doesn't produce one and nothing in this skill supports one.

What the detector skips as secondhand text: frontmatter, fenced and indented code, blockquotes, HTML comments, inline code, link targets, bare URLs, and anything inside straight or curly double quotes. P34 is the exception: it also reads link targets and URLs. A word that is being discussed rather than used belongs in one of those, which is why the reference files list watched words as inline code.

Deliberately excluded from the rules because they misfire on ordinary prose: `actually`, `key`, `valuable`, `fundamentally`, `robust`, `comprehensive`, `rather than`, curly apostrophes, single triplets (P10), and single ranges (P12).

## Reading the comparison

`rygentic-prosetool compare BEFORE AFTER` prints one JSON object with two lists, `added` and `dropped`. Each entry has a `kind`, a `value`, and the `line` in the text it comes from. It exits 1 when any entry fails, and 2 when an input can't be read.

| Kind | What is compared | Added | Dropped |
| --- | --- | --- | --- |
| `number` | Digits; zero to twelve also match when spelled out | Fails | Listed only |
| `name` | Capitalized words, except a plain word that opens a sentence | Fails | Listed only |
| `link`, `quote`, `code` | The link target, or the text inside the marks | Fails | Fails |
| `block` | Frontmatter, code blocks, blockquotes, HTML comments | Fails | Fails |

Line wrapping, thousands separators, quote style, and tracking parameters such as `utm_source` don't count as changes.

The comparison misses an invented claim that has no number or name, a name that opens a sentence, and a number moved to the wrong claim. Read for those.

## What not to flag

These are not reliable indicators on their own:

- **Perfect grammar and consistent style.** Many writers are professionals or have been edited. Polish does not equal AI.
- **Mixed casual and formal registers.** This often signals a person in a technical field, a young writer, or someone with neurodivergent prose habits, not a chatbot.
- **Bland or robotic prose.** AI prose has specific tells. Generic dryness without those tells is just dry writing.
- **Formal or academic vocabulary.** AI overuses specific fancy words (P07), not all fancy words. Don't flatten "ostensibly" or "constituent" just because they sound brainy.
- **Letter-style opening or closing on a comment.** Salutations and sign-offs predate ChatGPT by centuries.
- **Common transition words in isolation.** "Additionally", "moreover" and "consequently" are AI-coded only when piled up. One "however" is not a tell.
- **Curly quotes alone.** macOS, Word, Google Docs, and most CMSes curl quotes by default. They count only when stacked with other tells.
- **Em dashes alone.** Many editors and journalists use them often. They are evidence only when paired with formulaic, salesy rhythm. (The rewrite still removes them unless a voice sample says otherwise; this is about detection, not output.)
- **One short emphatic sentence.** Humans use clipped sentences to land a point. Flag staccato drama only when several short fragments appear in a row and inflate the tone.
- **"Honestly" or "look" mid-sentence.** Ordinary in casual writing. The tell is the standalone theatrical opener.
- **Unsourced claims.** Most of the web is unsourced. Missing citations prove nothing.
- **Correct, complex formatting.** Visual editors and templates produce clean output without any AI.
- **Secondhand text.** Never rewrite watched phrases inside quotations, titles, proper names, or examples where the phrase is being discussed rather than used.

When in doubt, look for clusters. A single em dash means nothing; em dashes plus rule-of-three plus "vibrant tapestry" plus a Conclusion section is a confession.

## Signs of human writing (preserve these)

When you see these, lean toward leaving the prose alone. They are evidence of a real person writing, and over-editing destroys what makes the piece sound human.

- **Specific, unusual, hard-to-fabricate detail.** A real address. A weird quote. "The lawyer who used to work upstairs from my dentist." LLMs round off specifics; humans hoard them.
- **Mixed feelings and unresolved tension.** "I think this is mostly good, but it bothers me, and I can't fully explain why." LLMs default to clean takes.
- **Dated, era-bound references.** Slang, memes, or in-jokes that map to a specific year and subculture. Models lag by a year or more.
- **First-person editorial choices the writer can defend.** If the writer can explain why they made a particular cut or used a particular word, that's a strong human signal.
- **Variety in sentence length.** Real writing alternates short and long. AI writing tends toward an even, mid-length cadence.
- **Genuine asides, parentheticals, or self-corrections.** "(I keep wanting to say 'almost' here, but it really was certain.)" Models rarely interrupt themselves like this.
- **Edits made before November 30, 2022.** ChatGPT's public launch. Anything older is, with very rare exceptions, not AI-written.

## Source

Based on [Wikipedia:Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), maintained by WikiProject AI Cleanup from observations of thousands of instances of AI-generated text. P36 and the choice of which phrases to script are this skill's own. The guide's key insight: LLMs use statistical algorithms to guess what should come next, so the result tends toward the most statistically likely result that applies to the widest variety of cases.
