# Rygentic Hooks

The hooks this repository runs in its own Claude Code sessions. `.claude/settings.json` runs
`rygentic-hooks <hook-event>` once per event, with the payload on standard input.

| Event | Handlers, in order |
| :- | :- |
| `PreToolUse` | Asks before a Write or Edit adds a lint or type suppression |
| `PostToolUse` | Applies safe ruff fixes and formats after a Write or Edit, then reports ruff and ty findings after a Read |
| `Stop` | Reminds Claude of the project checks when Python files changed since the last reminder |

To add behavior to an event, write a handler and add it to that event's `HookChain` in `main.py`.
To add an event, add its payload and output to `claude.py`, then wire it in `.claude/settings.json`.
A hook that cannot read its input exits 1, which Claude Code reports without blocking.
