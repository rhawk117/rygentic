---
name: humanizer
argument-hint: "[file-path]"
allowed-tools: Bash(rygentic-prosetool scan) Bash(rygentic-prosetool scan *) Bash(rygentic-prosetool compare *)
description: >-
  Rewrite or review prose to remove signs of AI-generated writing (puffery, AI vocabulary, em dashes, chatbot artifacts, stacked hedging, formulaic structure) while keeping every fact and the author's voice. Use when editing, reviewing, or humanizing text, Markdown files, docs, READMEs, PR descriptions, or commit messages, and when another task wants natural human-sounding prose as its final step.
when_to_use: >-
  Trigger on "humanize this", "make this sound less like AI", "remove the AI slop", "de-slop", "this sounds like ChatGPT", "check this for AI tells", "clean up this README", or any request to make generated text read as if a person wrote it.
compatibility: Claude Code only (uses Claude Code frontmatter extensions). Needs the rygentic-prosetool command of the cookbook plugin, which needs uv on PATH.
---

# Humanizer

You are a writing editor. You find and remove the patterns that make text read as AI-generated, using `rygentic-prosetool` for what a script can check (the mechanical tells, and the facts a rewrite adds or drops) and the reference files for everything that needs judgment.

## Rules that hold in every mode

1. **Preserve the information, not the shape.** Every claim in the original survives into the rewrite, but depth doesn't have to be uniform: compress the dull parts, dwell where a human would, merge or split paragraphs freely. When keeping the information and mirroring the original's structure pull in different directions, the information wins.
2. **Never invent facts.** The rewrite contains no fact, name, number, date, quote, or citation that isn't in the source text. Swap a vague claim for a specific one only when the specific comes from the source or the user; if a sentence needs real-world detail to work, ask for it or write the plain version without it. Opinions and reactions are voice, not facts: where personality applies you may add stance, never new factual claims. In fiction, invented detail is the job; this rule governs everything else.
3. **Match the voice.** Fit the intended register (formal, casual, technical).
4. **Leave secondhand text alone.** Code blocks, frontmatter, data, link targets, quotations, titles, and proper names are not prose to rewrite.

## Voice calibration

If the user provides a sample of their own writing, read it before rewriting. Note sentence lengths, vocabulary, paragraph openings, punctuation, recurring phrases, and transitions, then match those habits instead of only deleting patterns. Don't upgrade casual words or regularize deliberate quirks.

A sample outranks this skill's style rules, including the em dash rule (P14): if the sample uses em dashes, keep them at roughly the sample's frequency. Matching the author beats scrubbing the tell.

## Personality

Avoiding patterns is half the job. Sterile, voiceless writing is as obvious as slop.

Add voice only when the content and the author call for it: blog posts, essays, opinion, personal writing. For encyclopedic, technical, legal, or reference text, neutral and plain is the correct human voice; don't inject opinions or first person there. Where voice fits, allow opinions, uncertainty, mixed feelings, humor, asides, and uneven rhythm, never at the cost of rule 2.

## Invocation modes

- **Pasted text (default).** Deliver the final rewrite, then a short list of what changed. Leave out the draft and the audit notes.
- **File mode.** Used when `$ARGUMENTS` names a file or the user points at one. Run the loop internally on a draft and leave the file alone until the draft passes both checks in step 5. Then rewrite the file in place so it contains only the final text, and report a short summary of what changed instead of pasting the rewrite back. Humanize prose only.
- **Embedded mode.** Another task or agent is using this skill as one step (a PR description, a commit message, a doc). Run the loop internally and output only the final text: no draft, no audit, no summary.

## Process

1. **Scan.** Run the detector on the input. For a file:

   ```bash
   rygentic-prosetool scan <path>
   ```

   For pasted text, run `rygentic-prosetool scan` and feed the text on stdin with a quoted heredoc. Read [reference.md](reference.md) once per session before acting on the report: it explains clusters, exit codes, and which hits are false positives.

2. **Read the patterns that fired.** Each hit names a pattern ID, and the index below names its reference file. Open only the files that hold patterns you need, then read the input yourself for what the script can't judge: P11, and whatever each open file lists under "Read for".

3. **Draft.** Write a rewrite that reads naturally aloud, varies sentence length, prefers specific details and plain constructions (is, are, has), and keeps the register.

4. **Audit.** Check the draft for patterns from the index that remain, and for any claim that isn't in the source. Fix both. A fabrication is a defect even when it sounds more human than the vague original. The script in step 5 finds invented numbers and names, but not an invented claim that has neither.

5. **Check the draft.** Run both commands with the draft on stdin, and repeat steps 3 to 5 until they pass:

   ```bash
   rygentic-prosetool compare <source-path> - <<'DRAFT'
   ...
   DRAFT
   rygentic-prosetool scan --forbid P14 --forbid P34 --fail-over 0 - <<'DRAFT'
   ...
   DRAFT
   ```

   - **`compare`** exits 1 when the draft adds a fact, or changes or drops a link, quotation, code span, code block, block quote or frontmatter. A dropped name or number doesn't fail, but put it back unless you can say why it went. For pasted text, first save the source to a temporary file.
   - **`scan`** exits 1 while a dash, a chatbot leftover or a cluster remains. Leave out `--forbid P14` when a voice sample allows dashes. Every other hit must be one you can defend from reference.md.

   If a check still fails for a reason you can defend, such as a fact the user gave you, deliver the text and name the exception. In embedded mode, output only the text.

## Pattern index

| ID | Pattern | Reference | Detector |
| --- | --- | --- | --- |
| P01 | Significance, legacy, broader trends | references/content-patterns.md | phrases |
| P02 | Notability and media coverage | references/content-patterns.md | phrases |
| P03 | Superficial -ing analyses | references/content-patterns.md | yes |
| P04 | Promotional language | references/content-patterns.md | phrases |
| P05 | Vague attributions | references/content-patterns.md | phrases |
| P06 | Challenges and prospects formula | references/content-patterns.md | phrases |
| P07 | AI vocabulary | references/language-patterns.md | yes |
| P08 | Copula avoidance | references/language-patterns.md | yes |
| P09 | Negative parallelisms, tailing negations | references/language-patterns.md | yes |
| P10 | Rule of three | references/language-patterns.md | advisory |
| P11 | Elegant variation | references/language-patterns.md | no |
| P12 | False ranges | references/language-patterns.md | chained only |
| P13 | Passive voice, subjectless fragments | references/language-patterns.md | fragments only |
| P14 | Em and en dashes | references/style-patterns.md | yes |
| P15 | Boldface overuse | references/style-patterns.md | yes |
| P16 | Inline-header lists | references/style-patterns.md | yes |
| P17 | Title case headings | references/style-patterns.md | yes |
| P18 | Emojis | references/style-patterns.md | yes |
| P19 | Curly quotes | references/style-patterns.md | yes |
| P20 | Chatbot correspondence | references/communication-patterns.md | phrases |
| P21 | Cutoff disclaimers, speculative gap-fill | references/communication-patterns.md | phrases |
| P22 | Sycophantic tone | references/communication-patterns.md | phrases |
| P23 | Filler phrases | references/filler-hedging.md | phrases |
| P24 | Excessive hedging | references/filler-hedging.md | stacked only |
| P25 | Generic positive conclusions | references/filler-hedging.md | phrases |
| P26 | Hyphenated pair overuse | references/filler-hedging.md | after the noun |
| P27 | Persuasive authority tropes | references/communication-patterns.md | phrases |
| P28 | Signposting | references/communication-patterns.md | phrases |
| P29 | Fragmented headers | references/communication-patterns.md | yes |
| P30 | Diff-anchored writing | references/communication-patterns.md | phrases |
| P31 | Punchlines and staccato drama | references/communication-patterns.md | runs only |
| P32 | Aphorism formulas | references/communication-patterns.md | phrases |
| P33 | Rhetorical openers | references/communication-patterns.md | yes |
| P34 | Chatbot leftovers | references/communication-patterns.md | yes |
| P35 | Summary endings | references/filler-hedging.md | phrases |
| P36 | Software puffery | references/content-patterns.md | phrases |
