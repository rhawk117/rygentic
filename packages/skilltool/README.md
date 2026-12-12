# Rygentic Skilltool

Checks a Claude Code skill, and tunes its description until the right requests load it. Both commands
use the `claude` on your `PATH`.

```text
uv run rygentic-skilltool validate path/to/skill
uv run rygentic-skilltool tune --help
```

## Validate

`validate SKILL_DIR` runs `claude plugin validate`, then the checks it misses. `--strict` also fails
on warnings.

| Exit code | Meaning |
| :- | :- |
| 0 | The skill passes |
| 1 | The skill has errors, or warnings with `--strict` |
| 2 | The skill could not be checked |

## Tune

`tune` measures which skills load for a set of labeled requests, then improves the descriptions one
rewrite at a time. Part of the requests is held back, and a rewrite is kept only when it scores better
on those. An agent writes the rewrites; the tool hands out the work and keeps the score.

The trigger set is a YAML list. Quote a request that contains `#`, and leave `skills` empty for a
request that should load none:

```yaml
- request: "which epic owns this ticket"
  skills: [jira]
- request: "write a haiku about autumn"
  skills: []
```

A run goes through these commands, repeating `next` and its answer until `next` prints `done`:

| Command | What it does |
| :- | :- |
| `init --skills PATH --triggers FILE` | Starts a run |
| `next` | Prints the next piece of work: `route`, `judge`, `propose` or `done` |
| `route` | Sends each request to a headless `claude` session and records the skills it loads |
| `submit --packet ID --answer FILE` | Answers a `judge` or `propose` packet |
| `status`, `report` | Show the scores, as JSON or as Markdown |
| `apply` | Writes the tuned descriptions to the skill files. `--dry-run` only lists them |
| `lint --skills PATH` | Finds descriptions that compete for the same requests, without a run |

`route` gives `claude` stub copies of the skills, with only the fields that affect loading, in a
temporary project where `Skill` is the only tool. Each request is one session on your account. When a session
fails, the finished ones are kept, and running `route` again continues from there.

`init --judge subagent` avoids those sessions: `next` then prints packets for an agent to judge, which
shows how the descriptions read but not what Claude Code really loads.

The run is saved in `.skill-tuning/state.json`; `tune --state FILE` changes that.
