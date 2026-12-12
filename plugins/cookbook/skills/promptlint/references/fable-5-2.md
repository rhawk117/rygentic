# Claude Fable 5.2

Sources: [Prompting Claude Fable 5.2](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2) and [Work with Fable](https://code.claude.com/docs/en/model-config#work-with-fable) in the Claude Code docs, checked 2026-12-12. The text blocks are Anthropic's own wording.

Suited to tasks larger than one sitting and to ambiguous problems: root-cause investigations, outages, architecture decisions. Describe the outcome, not the steps, and hand over work you would normally split up.

## Effort

- Claude Code defaults to `medium`, which suits interactive coding. The API defaults to `high`, which suits hard coding, research and long unattended runs.
- `low` suits well-specified tasks and fast subagents.
- Use `xhigh` only for the hardest long-running work where a gain was measured.
- Early stops are more likely at `low` and `medium`. Pair those levels with the finishing text below for agentic work.

## Remove from the prompt

- Reminders to test or check. The model verifies its work with less prompting. Keep the project's check commands and expected results: they are facts, not reminders.
- Absolute rules. The model treats "never" as absolute. Write "ask for approval before deleting files" instead of "never delete files" when it should keep judgment, and give each rule its scope and reason.
- Broad approval rules. A rule that listed "sending messages to people outside this conversation" made it hold back about half of its routine requests. Name the exact actions that need approval and the routine steps that don't.
- "Stop and review at the first error" and similar stopping conditions you don't need.
- Standing instructions to delegate, when it starts more subagents than the task needs.
- A large token budget for the task. Removing it lowered cost with equivalent performance on coding tasks.
- "Answer directly without deliberating". It doesn't stop the thinking at `medium` and above. Lower the effort.
- Hard style limits such as "20 words or fewer per sentence". The model follows them closely and the prose turns choppy.

## Add when the prompt has this risk

**Long, multistep task.** In testing at `medium`, about half as many sessions ended with work left that could have continued, and output tokens rose by about 30 percent. Keep a separate confirmation rule for risky or irreversible actions.

```text
# Finishing work
Please avoid stopping while you still owe work the user asked for. Be persistent and do not stop unless needed.

While status notes are welcome, as is clarifying with the user on open decisions, carry on with work that does not depend on the user's answer without unnecessary stops.

If you notice yourself inviting the user to redirect you or offering to wait, instead proceed on the next part of the task. You may meet ordinary obstacles like errors, timeouts, locked files, empty results or failing tools. Diagnose them first, and when they are not real blockers, work through them with the access you have (wait and retry, fix the request, use another tool or source) rather than stopping unnecessarily.

If someone clearly decided something is a hard blocker, such as a file marked not to be touched, access that was intentionally withheld, or a safety guardrail, leave it alone, say plainly what you found, and look for another safe way to finish the task. Stopping before the task is complete is very rarely merited, as in when the task can't move forward without user input, or where the blocker is deliberate and should not be worked past. This does not override the need for confirmation on risky or destructive actions.
```

**The structure should improve along with the change.** Without this line the model tends to add to the existing structure, even when that duplicates code. With it, output tokens rose by 70 to 80 percent and the model made changes nobody asked for. Leave it out when the diff must stay small: a rule against refactoring does not cancel it.

```text
You are the owner and long-term maintainer of this codebase, and its design is up to you.
```

**A person follows along.** Output tokens per task rose by roughly 20 percent.

```text
Before you start, say in a line what you're about to do; brief updates while you work help the user follow along. Close with a short recap that stands on its own (what you found, what you did, and what's next), so a reader who only sees the last message has the full picture.
```

**Someone who did not see the work reads the final report:**

```text
# Communicating clearly
Write for an intelligent but low-context reader. The person reading has not seen your tool calls, your reasoning or the files you opened, and may be switching in from other work. Messages should generally be self-contained: the reader should understand what you mean without having to dig for other context. Put the key points in the first few sentences. Practice progressive disclosure in your sentence order, and do not use undefined references and ideas in line 1 that won't make sense until the reader reaches line 12.

Use plain words, and write in clear, understandable full sentences. Do not use a term or abbreviation that you made up during the work. Say what the thing is in a way any reader would understand. Write mostly in the style of ASD-STE100 Simplified Technical English: short sentences, one idea per sentence, active voice, and consistently using the same word for the same thing. Use a paragraph of flowing prose where ideas connect, and keep bullets for lists of separate items. Leave out unnecessary details unless the reader asks and practice concision, but do ensure that your messages have the key context. Aim to make your user-facing text as human-readable and clear as possible.
```

**Follow-up messages.** Tell the user to answer with the exact step, such as "Yes, run the migration on the staging database", instead of "continue".
