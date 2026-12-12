# Claude Haiku 5.5

Source: [Prompting Claude Haiku 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-haiku-5-5), checked 2026-12-12. The text blocks are Anthropic's own wording.

## Effort

- Start at `medium`, the default, for most work, including agentic coding.
- `low` suits short tool tasks and simple, high-volume requests. In long agent prompts the model is more likely to skip a search, stop early or skip a check at this level.
- `high` suits longer agent tasks and strict instruction following.
- Before using `xhigh` or `max`, compare quality, cost and speed with Sonnet 5.5.

## Write it this way

- Keep the prompt short. With a short system prompt the model rarely stops before the work is done. With a long coding-agent system prompt at `low` effort it sometimes does.

## Remove from the prompt

- "Answer directly" as a way to stop the thinking. It didn't work in testing. Lower the effort.
- Blanket search rules, such as "search for any present-day factual question". They made the model search on half of the prompts that needed no search, with no more correct answers.

## Add when the prompt has this risk

**Multistep task, mostly at `low`.** Moving from `low` to `medium` roughly halved early stopping without this text, and more than doubled the output tokens.

```text
Keep working until everything the user asked for is done, and only stop to ask when you can't go on without the user or before a risky step.
When the work the user asked for is done and checked, stop and report. Don't add new features, docs, or refactors that weren't asked for. If you think one would help, mention it at the end instead of doing it.
```

**Code changes at `low` or `medium`.** The model checked its changes more often with this text, at the cost of more tokens:

```text
When you change code that can be run, built, or type-checked, run a real check that exercises the change before reporting it done: the project's tests, type-checker, or build, or the changed command itself. A syntax-only check, or a check command that failed to start, does not count; if all that is missing is the project's declared dependencies, install them with its own package manager and lockfile (for example, npm install or pip install -r requirements.txt), never through sudo or the system package manager, unless told not to. Only if no real check can run here, say which one you did not run and why instead of reporting the change as done.
```

**The task needs a web search.** Give today's date, then this text:

```text
Your training data ends well before today's date. Records, office holders, prices, versions, rules, and anything "latest" may have changed since then, so search for those before you answer, even when you feel sure. Facts that can't change need no search. When the answer depends on where the user is, put the user's country or region in the search query.
```
