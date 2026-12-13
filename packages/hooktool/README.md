# Rygentic Hooktool

Checks Claude Code hooks: the configuration that registers them, and what a hook script prints.

```text
uv run rygentic-hooktool validate .claude/settings.json
uv run rygentic-hooktool test .claude/hooks/guard.py payload.json --expect-exit 2
```

| Exit code | Meaning |
| :- | :- |
| 0 | The hook passes |
| 1 | The hook has errors, or warnings with `validate --strict` |
| 2 | The hook could not be checked |

## Validate

`validate HOOKS_FILE` takes a plugin's `hooks/hooks.json`, or a settings file with a `hooks` key. It
checks the fields of every handler, runs `claude plugin validate` on a copy, then looks for what both
miss: scripts that do not exist, matchers that are not a valid regular expression, missing timeouts,
and timeouts too long for a hook that enforces a policy. It uses the `claude` on your `PATH`.

## Test

`test SCRIPT PAYLOAD` runs the script with the JSON payload on stdin, the way Claude Code does, and
checks the result against the output rules of the event named in the payload's `hook_event_name`. A
payload without a known event name gets a warning, and those rules are skipped.

| Option | Expectation |
| :- | :- |
| `--expect-exit CODE` | The exit code. The default is 0 |
| `--expect-field KEY[=VALUE]` | A dotted key in the JSON output, such as `hookSpecificOutput.permissionDecision=deny`. Repeatable |
| `--expect-silent` | Nothing on stdout |
| `--malformed` | Sends invalid JSON, to see how the script fails |
| `--timeout SECONDS` | The time limit. The default is 15 |

`.py` scripts run with the Python of this package, `.sh` with `bash`, `.ps1` with PowerShell, and `.js`,
`.mjs` and `.cjs` with `node`. Any other file is run directly.
