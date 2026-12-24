# Rygentic Usagetool

Collects metadata about Claude Code sessions into a local store, then aggregates and analyzes it.
`rygentic-usagetool` prints one JSON document on stdout. Problems go to stderr as one line.

## Commands

| Command | Arguments | Prints |
| - | - | - |
| `scopes` | `[--include-temporary]` | the repositories that have live transcripts |
| `collect` | `--store DIR` and a scope | what was added, updated, left unchanged or unreadable |
| `aggregate` | `--store DIR`, a scope, `--metric A,B`, `[--by D,E] [--bucket day\|week\|month] [--where D=V] [--limit N]` | one row per group (50 by default) |
| `aggregate --list` | none | the metrics with their unit, direction and dimensions |
| `report` | `--store DIR` and a scope | coverage, totals, distributions, trends, insights and warnings |
| `query` | `--store DIR SQL [--limit N]` | the rows of one SQL statement over the saved tables (200 by default) |
| `excerpt` | `--session ID --entry UUID [--context N]` | the messages around one entry of a live transcript |

A scope is exactly one of `--session ID`, `--repo PATH` or `--all`. A folder or worktree given to
`--repo` means its repository. `--all` leaves out sessions under the temporary folder unless
`--include-temporary` is given.

`--repo` and `--all` take `--since` and `--until`, each a date such as `2026-03-01` or a number of
days ago such as `14d`. A date given to `--until` is included. Without `--until` the period ends now,
and without `--since` it starts 14 days before its end. A session belongs to the period it started
in. `collect` also reads the period of the same length before, so that `report` can compare the two.

Every command takes `--config-dir`, which defaults to `CLAUDE_CONFIG_DIR` and then `~/.claude`.
Only `collect` writes, and it writes under `--store` only.

```sh
rygentic-usagetool collect --store DIR --repo . --since 14d
rygentic-usagetool report --store DIR --repo . --since 14d
rygentic-usagetool excerpt --session ID --entry UUID
```

### Exit codes

| Code | Meaning |
| - | - |
| 0 | the command ran |
| 1 | `collect` could not read a source, or the reader of stdout closed the pipe |
| 2 | the command could not run, such as `report` on a store that does not hold the scope yet |

## Metrics

A rate is the sum of its numerators over the sum of its denominators in a group, and null when the
denominator is zero. A sum over values that are all unknown is null, not zero.

| Metrics | Unit | Dimensions |
| - | - | - |
| `sessions`, `cost_usd`, `lines_added`, `lines_removed` | count, usd, lines | shared |
| `turns`, `interruption_rate`, `turn_active_ms` | count, ratio, ms | shared, `trigger`, `command` |
| `responses`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `cache_hit_ratio` | count, tokens, ratio | shared, `trigger`, `command`, `agent_type`, `model`, `effort`, `context_band` |
| `calls`, `error_rate`, `denial_rate`, `nested_call_share`, `call_duration_ms`, `result_bytes` | count, ratio, ms, bytes | shared, `trigger`, `command`, `agent_type`, `tool`, `program`, `file`, `skill`, `plugin`, `mcp_server`, `error_kind`, `context_band` |
| `agents`, `agent_unfinished_rate` | count, ratio | shared, `agent_type`, `model` |
| `hook_runs`, `hook_failure_rate`, `hook_duration_ms` | count, ratio, ms | shared, `agent_type`, `hook` |
| `compactions`, `api_errors`, `pushes`, `pull_requests` | count | shared, `agent_type` |

The shared dimensions are `repository`, `branch`, `session`, `weekday` (1 is Monday) and `hour`.
A request may use a dimension only when every metric in it has that dimension.

## Times and trends

All times are UTC, in the output, in `--since` and `--until`, and in the `weekday`, `hour` and
`--bucket` groups. A report compares a period with the one before it. A trend of a rate compares the
rates. A trend of a plain amount, such as `cost_usd` or `output_tokens`, compares the mean per
session, so that periods with different numbers of sessions stay comparable.

## What is saved

The store holds, per session: the repository, branch, title, version and entry point, times, cost
and line counts, and for each turn, response, tool call, subagent, hook run and event its times,
ids, names, statuses and sizes. That includes the model, token counts, tool, skill, plugin and MCP
server names, the program name of a shell command, the slash command, and file paths relative to the
repository.

The store never holds the text of a prompt, a reply, a tool input or a tool output. Of a prompt it
keeps the length, and of a shell command only the program name. A session title is saved, cut to 256
characters.

`excerpt` is the one command that prints text from a transcript. It reads the live transcript, saves
nothing, masks likely secrets and reports how many it masked. The masking is a best effort that
recognizes common shapes, not a guarantee, so treat an excerpt as sensitive.
