# vibe-code

Skills for building Claude Code skills and tuning when they trigger.

| Skill | What it does |
| :-- | :-- |
| `create-skill` | Interviews you about the skill, records your use cases as `claude plugin eval` cases, then builds, validates and evaluates it |
| `tune-skill-descriptions` | Runs labeled requests through real Claude Code routing and keeps a description rewrite only when held-out requests improve |

## Install

```text
/plugin marketplace add rhawk117/rygentic
/plugin install vibe-code@rygentic
```

The plugin needs [uv](https://docs.astral.sh/uv/) on PATH. The first run of a check downloads its pinned dependencies, and Python 3.14 if you don't have it.

On native Windows the command doesn't run, because it is a shell script. Use WSL. claude.ai and Cowork don't install plugins that ship a command.

## Cost

`tune-skill-descriptions` and the evaluation step of `create-skill` start real Claude Code sessions on your account. Both skills show you an estimate and ask first.

## The command

While the plugin is enabled, Claude can run `rygentic-skilltool`. The [skilltool README](../../packages/skilltool/README.md) lists its commands and exit codes.

## Working on this plugin

`src` links to the packages in this repository, and Claude Code copies the linked files when it installs the plugin. A pre-commit hook regenerates `requirements.txt` from `uv.lock`.
