---
name: promptlint
description: >-
  Writes, improves and reviews prompts for Claude Code, tailored to the Claude model that will run them with Anthropic's official prompting guidance for that model. Use when the user wants a prompt written, tightened or checked before they run it, hands over a draft prompt, or moves a prompt from one Claude model to another.
---

# Prompt Lint

Produce prompts that a coding agent can execute end-to-end without the user in the loop. The failure modes this skill exists to prevent: agents stop when the work _looks_ done (so every prompt needs a check the agent can run), agents act on assumptions instead of the codebase (so every prompt directs investigation first), and agents overreach (so every prompt draws a scope boundary). A prompt missing any of these three shifts the verification burden back onto the user.

## Workflow

### 1. Intake

Establish before writing anything:

- **Task type**: bugfix, feature, refactor, investigation/plan, migration, or review. This picks which sections the prompt needs.
- **Target model**: which Claude model will run the prompt. See step 2.
- **What's already known**: repo/stack, symptom or goal, constraints, the project's verification commands.

### 2. Pick the model guidance

Anthropic publishes a prompting guide for each current model, and they disagree: a line that helps one model wastes tokens or causes early stops on another. Settle the model before writing.

Take the first that applies, and state the choice under **Assumptions** unless the user named the model:

1. The model the user names.
2. The model set where the prompt will run: `--model`, or the `model` field of the agent or skill.
3. The model of this session.

Then read one file:

| Model | Read |
| --- | --- |
| Opus 5.6 (`opus`) | The official page, with `WebFetch` |
| Opus 5.5 | `references/opus-5-5.md` |
| Fable 5.2 (`fable`) | `references/fable-5-2.md` |
| Sonnet 5.6 (`sonnet`) | The official page, with `WebFetch` |
| Sonnet 5.5 | `references/sonnet-5-5.md` |
| Haiku 5.5 (`haiku`) | `references/haiku-5-5.md` |
| Any other model | The official page, with `WebFetch` |

The aliases are those of the Anthropic API. Some cloud providers resolve them to older models, so ask for the version when the user runs on one. With `opusplan`, use the Opus guidance for a planning prompt and the Sonnet guidance for an implementation prompt.

Where the table says the official page, fetch `https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-<family>-<version>.md`, for example `prompting-claude-opus-5-6.md`. When that page doesn't exist, fetch `claude-prompting-best-practices.md` from the same folder: its "Model-specific guidance" table lists every guide. Tell `WebFetch` to return the sections on effort, scope, verification, subagents and early stopping, with the suggested prompt text word for word. If nothing can be fetched, say that the prompt follows the general rules only, and don't present another model's guidance as that model's.

Apply the file this way:

- Follow its **Remove** list, also where it contradicts a section or snippet below.
- Add one of its text blocks only when this prompt has the risk the block names. Anthropic's advice is to add them one at a time, for behavior you have seen.
- Keep a block's wording, because that is the text Anthropic tested. Change only a detail that doesn't fit, such as a package manager the project doesn't use, or "stop to ask" in a run nobody watches.
- Anthropic wrote the blocks for system prompts. In a single prompt, put a block about scope in `<constraints>` and any other block in its own section, such as `<finishing>`. For a prompt that runs repeatedly, suggest `--append-system-prompt`.

On every model in the table, leave out any request to write out the thinking or reasoning: it can be declined as `reasoning_extraction`. Ask for a short explanation or a summary of the actions instead.

### 3. Interview, only for load-bearing gaps

Ask at most 2–4 targeted questions, via the `AskUserQuestion` tool. Only four gaps justify a question:

1. **Scope boundary**: what must NOT change.
2. **Verification gate**: which commands prove success (test runner, linter, type checker, build).
3. **Undiscoverable context**: symptoms, environment quirks, decisions already made, prior failed attempts. The agent can read the code; it cannot read history or intent.
4. **Done criteria**: what the user will check to accept the work.

Do not interrogate. If the user said to skip questions, is unavailable, or already covered these: proceed, and surface every guess in an **Assumptions** list alongside the deliverable. Never block on a question you can answer with a reasonable stated assumption.

### 4. Assemble the prompt

Build from the architecture below, then read `references/claude-code.md` and adapt the prompt to it.

For proven prompt language covering common failure modes (overengineering, hardcoding to tests, hallucinated claims, action defaults), pull from `references/snippets.md` rather than reinventing. Adapt the snippets; don't paste them wholesale.

### 5. Deliver

Output, in order:

1. The prompt in a fenced block, using a four-backtick outer fence so any inner code fences render intact. Ready to paste, with no placeholders unless the user chose placeholder mode, and then mark each one `TODO(<what>)`.
2. **Run with**: the model and effort level, and why in one line, such as `claude --model sonnet --effort high`. For an unattended run, add a `/goal` condition taken from `<verification>`. Name each block that came from the model's guide, say if you changed it, and link the guide.
3. **Assumptions**: every guess made, one line each. Omit the section if none.
4. **Attach when running**: files, screenshots, or error output the user should provide alongside the prompt (e.g. `@path/to/file` references, or error output piped in).

Outside these sections, keep commentary to a couple of sentences. If the prompt is long or the user wants a file, write it to `prompt-<slug>.md` instead of only printing it. When the caller sets a line budget, honor it: trim optional sections before load-bearing ones.

## Prompt architecture

House format: trim, well-formed XML sections containing Markdown. XML tags let the agent parse instruction boundaries unambiguously; Markdown inside keeps each section readable. Include only sections that earn their place: a small bugfix prompt might need four. Never pad to fill the template.

| Section | Carries | Include when |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| `<objective>` | What, where, and _why it matters_. One short paragraph. | Always |
| `<context>` | Facts the agent cannot discover: symptom, environment, history, decisions already made. | There are such facts |
| `<discovery>` | Investigation before changes: named files to read, flows to trace, assumptions to confirm against the code. | Always for non-trivial work |
| `<constraints>` | Scope boundary (what must not change), minimal-change expectation, conventions shown by pointing at an existing exemplar file, not describing style abstractly. | Always |
| `<verification>` | The exact commands and expected results. Require evidence in the report: actual output, not "tests pass". | Always, non-negotiable |
| `<output>` | What the final report contains: changed files, evidence, and anything discovered that contradicts this brief. | Agent runs unattended or reports to the user |
| `<examples>` | 3–5 input→output pairs in `<example>` tags. | Output format matters and prose can't pin it down |

Content rules that make the difference:

- **State instructions positively.** "Write prose paragraphs" beats "don't use bullets": the agent needs to know what to do, not only what to avoid.
- **Attach a why to every non-obvious constraint.** Agents generalize from reasons; a bare rule gets applied literally and nowhere else. "Don't touch token issuance: it's mid-migration and another branch owns it" steers judgment in cases the rule didn't anticipate.
- **Goal over recipe.** For complex work, state the goal and quality bar and let the agent plan; a guessed step-by-step recipe is usually worse than the plan the agent forms after investigating. Prescribe sequence only when order genuinely matters (migrations, deploy steps).
- **The new-colleague test.** Read the finished prompt as a competent engineer with zero context on this repo. Anything confusing to them is confusing to the agent. Ambiguity in, garbage out.
- **Trim ruthlessly.** Every line must change agent behavior. Padding buries the load-bearing lines, and a bloated prompt gets its rules ignored just like a bloated instructions file.
- **Don't restate what the agent's persistent config already covers.** If the repo has CLAUDE.md or `.claude/rules/*.md`, reference it ("follow the conventions in CLAUDE.md") instead of duplicating it, because duplication drifts.

## Anti-patterns to catch

| Smell | Fix |
| ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| "Fix the login bug" | Symptom + likely location + what fixed looks like + a reproducing test |
| Prescribing implementation the agent should discover | Move it to `<discovery>` as a question to answer |
| "Do not X" with no alternative | Say what to do instead |
| Success by assertion | Verification commands + evidence requirement |
| Pasting whole files the agent can read | Reference the path; paste only what the agent can't access (logs, screenshots, external docs) |
| Tests exist and the task is "make them pass" | Add general-solution language from `references/snippets.md` |
| Conflicting instructions ("be thorough" + "change as little as possible") | Resolve the priority explicitly in the prompt |
| Written for a different model | Apply the **Remove** list of the target model's guide, then check the effort level |

## Review mode

When the user brings an existing prompt: audit it against the architecture table, the anti-pattern list and the guide of the model that will run it, then return a revised prompt plus a short list of substantive changes and why each matters. Don't nitpick wording that doesn't change agent behavior.
