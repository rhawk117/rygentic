# Claude Sonnet 5.5

Source: [Prompting Claude Sonnet 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-5), checked 2026-12-12. That page calls the Sonnet 5 guidance "a reasonable starting point", so items marked (Sonnet 5) come from [Prompting Claude Sonnet 5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5). The text blocks are Anthropic's own wording.

Suited to well-specified work. For the hardest long-horizon work, Anthropic recommends an Opus model, so say so when the task is one.

## Effort

- For agentic coding, start at `medium` (the Claude Code default) when the task is well specified, and `high` when it is harder or longer.
- At `low` the model can skip checking a change. At `low` and `medium` it is more likely to stop and check in on long tasks. Try a higher level before adding prompt text.
- At higher effort, or on an open-ended request, it can do more than was asked. At `xhigh` and `max` it can start its own review rounds, so run routine work at `high` or below.

## Write it this way

- State the scope of every instruction. The model reads prompts literally and does not carry an instruction from one item to the next: "Apply this formatting to every section, not just the first one" (Sonnet 5).
- Put the task, intent and constraints in the first message. Details that arrive over several turns cost tokens and sometimes quality (Sonnet 5).

## Remove from the prompt

- "Think less" lines. They don't reliably reduce thinking. Lower the effort.
- "Only use tools when strictly necessary" and "minimize tool calls", when answers depend on current details.
- "Hold all findings for the final response", when the user wants progress updates.
- "Only report high-severity issues", "be conservative" or "don't nitpick" in a review prompt, unless the threshold is concrete (Sonnet 5).

## Add when the prompt has this risk

**Multipart task at `low` or `medium`.** To keep the diff to what was asked, use the second paragraph alone: the model tends to add tests, docs and small supporting files at every effort level.

```text
Keep working until everything the user asked for is done, and only stop to ask when you can't go on without the user or before a risky step.

When the work the user asked for is done and checked, stop and report. Don't add features, tests, files, docs, or refactors that weren't asked for. If you think one would help, mention it at the end instead of doing it.
```

**`xhigh` or `max` effort.** In testing at `max`, this cut session cost by about a third with no change in quality.

```text
When the work the user asked for is done and its checks pass, stop and report. Don't start extra rounds of review or hardening on your own, and don't launch reviewer subagents unless the user asked for a review. If you think a deeper review is worth doing, say so at the end.
```

**Changes reported as done without a check, mostly at `low`:**

```text
When you change code that can be run, built, or type-checked, run a real check that exercises the change before reporting it done: the project's tests, type-checker, or build, or the changed command itself. A syntax-only check, or a check command that failed to start, does not count; if all that is missing is the project's declared dependencies, install them with its own package manager and lockfile (for example, npm install or pip install -r requirements.txt), never through sudo or the system package manager, unless told not to. Only if no real check can run here, say which one you did not run and why instead of reporting the change as done.
```

**The user wants ideas, options or a plan:**

```text
When the user asks for ideas, options, or a plan, give them that and stop. Don't start building or changing anything until they say to go ahead.
```

**Code review that should find everything** (Sonnet 5):

```text
Report every issue you find, including ones you are uncertain about or consider low-severity. Do not filter for importance or confidence at this stage - a separate verification step will do that. Your goal here is coverage: it is better to surface a finding that later gets filtered out than to silently drop a real bug. For each finding, include your confidence level and an estimated severity so a downstream filter can rank them.
```
