# Which fix suits which finding

Read this in step 5, when the findings and their causes are known. The table under "Where a fix belongs" picks the place; the sections after it cover each kind of finding.

## Where a fix belongs

| What the cause shows | Where the fix goes | Made with |
| - | - | - |
| Claude did not know a fact about this repository (a command, a needed service, a generated folder) | one line in `CLAUDE.md` | a direct edit |
| The fact matters only for some files | a rule file with `paths` | `create-rules` |
| It must happen every time, whether or not Claude remembers | a hook | `create-hooks` |
| Claude redid a procedure of several steps, each time a little differently | a skill | `create-skill` |
| Reading filled the context before the work began | a subagent for the reading | `create-subagent` |
| A call the user wants was denied or needed approval | a permission rule in the settings | a direct edit, shown first |
| The repository itself is at fault (a flaky test, a missing script, no setup step) | the code or its scripts | a task of its own |
| The way of working is at fault (one very long session, several tasks in one) | a habit for the user | nothing to edit |

Check first whether a rule for it exists already. If it does and was not followed, don't add a second one: make it shorter and more exact, move it to where it loads, or turn it into a hook.

A line in `CLAUDE.md` is read in every session, so it has to earn its place. Write it as the exact command or path, not as advice: "Before `npm test`, start the database with `docker compose up -d db`", not "Make sure the environment is ready".

## Failure loops

Find what ended the loop. That is usually the missing fact.

- **Something was not installed or not running:** the exact command that fixed it, as a line in `CLAUDE.md`. When it is needed in every session, a hook at session start.
- **Wrong command or flag:** the right one, in `CLAUDE.md`.
- **Something outside was busy or locked** (a state lock, a rate limit, a CI run): how to check for it before the slow command, and to stop and report after the second failure with the same error instead of trying again.
- **The code was simply wrong and each try got closer:** that is normal work. No fix.

Number to watch: failed calls of that program (`aggregate --metric error_rate,calls --by program`).

## Denied calls

The kind of denial decides the fix. Read the reason in the excerpt before you propose anything.

| Kind | Meaning | Fix |
| - | - | - |
| `permission-rule` | a deny rule matched, or the call needed an approval that nobody gave | Find the rule in the settings. If it protects something on purpose (generated files, secrets), keep it and tell Claude the right way in `CLAUDE.md`. If it is wider than meant, propose a narrower one. If nobody was there to approve, propose an allow rule for exactly that call |
| `user-rejected` | the user said no | Read what they said next. The same objection in several sessions is a rule; a single one is not |
| `automode-blocked` | the check of auto mode refused the action, with a reason | Take the reason seriously and look for a way of working that doesn't need the action. Propose an allow rule only when the user clearly wants this action, and say what it opens up |
| `automode-unavailable` | the check of auto mode gave no verdict, which passes by itself | No rule about Claude's behavior helps. If it costs a lot of time, a narrow allow rule for safe calls, such as edits in the source folder, avoids the check |

Never propose turning a protection off as a whole, a rule that allows every command, or a way around a denial.

Number to watch: `denial_rate` of that tool.

## File churn

- **The user kept correcting the result:** the request left something open. Agree on an example or a plan first, or keep the preference as a rule.
- **Each edit was followed by a failing check:** treat it as a failure loop.
- **One big file that every task touches:** splitting it is a task of its own.
- **Many edits, one good result:** no fix.

## Hooks

- **Slow** (`total_seconds` high): a narrower matcher, fewer events, or a faster command. When `timed_share` is well below 1, the real time is higher than shown.
- **Failing** (`failed_share`): repair it with `create-hooks`.
- **Blocking often** (`hook_blocks`): read what the hook said. When it is right, Claude doesn't know the rule behind it: have the message say what to do instead, and put the rule in `CLAUDE.md`. When it blocks on its own error (a config it can't read), repair the hook. When it blocks half-finished work after every edit, let it only format there and run the check when Claude stops.

## Context and delegation

- **More failures at a fuller context, or frequent compactions:** one task per session, `/clear` between tasks, and subagents for wide reading. Treat it as a hint unless the excerpts show that Claude lost track of something.
- **Subagents that don't finish** (`unfinished_share`): smaller tasks, or a clearer end in the agent's instructions.

## Cost

Cost alone is not a problem. Report where it goes, and propose something only when the money bought little: a loop, long idle context, or a large model doing simple reading in subagents.

## When not to propose a fix

- It happened once, and Claude recovered in a try or two.
- The finding rests on fewer than five sessions and the cause isn't plain in the excerpt. Report it, and suggest looking again later.
- The only support is a correlation or an outlier.
- The cause is unknown.
