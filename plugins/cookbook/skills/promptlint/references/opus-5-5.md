# Claude Opus 5.5

Source: [Prompting Claude Opus 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5), checked 2026-12-12. That page calls the Opus 5 guidance "a reasonable starting point", so items marked (Opus 5) come from [Prompting Claude Opus 5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5). The text blocks are Anthropic's own wording.

Strongest on multistep work in a real repository, such as carrying a change through a large code base until its tests pass. Give it the complete task up front and let it run (Opus 5).

## Effort

- Start at `medium`, the default. It matched or beat Opus 5 at `high` on coding. On several coding evaluations `low` came close, at much lower cost.
- Use `xhigh` or `max` only where a gain was measured. The model thinks more per turn than Opus 5 at the same level, most of all at these two.
- To get less thinking, lower the effort. That works more reliably than asking for it in the prompt.

## Remove from the prompt

- Standing verification steps, such as "include a final verification step" or "use a subagent to verify", and "double-check your answer". The model already checks its work, and these cause over-verification (Opus 5). Keep the project's check commands and expected results: they are facts, not reminders.
- "Think carefully before answering". In a chat product, removing such a line made replies start sooner with no clear loss of quality.
- "Only report high-severity issues" or "be conservative" in a review prompt. The model can take it literally and report less. Ask for everything and filter afterwards (Opus 5).

## Add when the prompt has this risk

**Narrow task that could grow** (Opus 5):

```text
Deliver what was asked, at the scope intended. Make routine judgment calls yourself, and check in only when different readings of the request would lead to materially different work. If the request seems mistaken or a better approach exists, say so in a sentence and continue with the task as asked rather than quietly narrowing, widening, or transforming it. Finish the whole task, and stop short of actions that are clearly beyond what was asked.
```

**Subagents are available and the task is small or cost matters** (Opus 5):

```text
Delegate to a subagent only for large tasks that are genuinely independent and parallelizable, such as a wide multi-file investigation. Do not delegate work you can finish yourself in a handful of tool calls, and do not use subagents to verify or double-check your own work. If one subagent can complete the task, use one rather than several, and keep spawn counts low.
```

**The output is a document** (Opus 5):

```text
Match the length of written documents to what the task needs: cover the substance, but do not pad with filler sections, redundant summaries, or boilerplate.
```

**Loosely specified work across several connected apps**, when the records it will search are trusted:

```text
Before taking any action, explore broadly with tool calls: list and open the emails, documents, spreadsheet tabs, and records across the available apps that could be relevant to this task, including ones the task does not explicitly mention, and use what you find.
```

**Frontend work without a design direction.** "Avoid a generic AI look" mostly swaps one default style for another. Name the patterns to avoid, for example a cream or off-white background, italic accent words in headlines, numbered section labels, monospace labels and pill-shaped buttons. Extend the list after the first result.

**Fully unattended run.** The model can end a turn with a progress report while work is still open. Give it a task list to keep current, state the completion condition, and add the text below. Leave the text out when a person is there to answer, and keep a separate confirmation rule for risky or irreversible actions.

```text
A standing instruction from the user, the person you are working for. It is about how your turns end. A message with no tool call in it ends your turn, and the work stops there until you are asked to continue. The user has seen you end turns in four ways while work they asked for was still owed, and does not want any of them. One: a long summary of what was done that closes by announcing the next step and has no tool call, so the next thing never starts. Two: an offer to carry on with something unless the user would prefer otherwise, which stops to wait for an answer the user was not going to give. Three: a list of decisions for the user when, by your own account, none of them blocks the rest of the work. Four: deciding that this is a good place to report, because the turn has been long or a milestone is done. Status notes are welcome, and so are your recommendations on open decisions, but put them in the same message as your next tool call and carry on with whatever does not depend on the user's answer. If you notice yourself inviting the user to redirect you or offering to wait, delete it and do the next thing. The stops the user does want are the ones where nothing can move without them, or where the thing blocking you is deliberately protected from you. This does not override the need for confirmation on risky or destructive actions.
```
