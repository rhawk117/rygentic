# cookbook

Skills for building Claude Code skills, subagents, hooks and rules, for cleaning up prompts and prose, and for finding out what goes wrong in your past sessions.

| Skill | What it does |
| :-- | :-- |
| `create-skill` | Interviews you about the skill, records your use cases as `claude plugin eval` cases, then builds, validates and evaluates it |
| `tune-skill-descriptions` | Runs labeled requests through real Claude Code routing and keeps a description rewrite only when held-out requests improve |
| `create-subagent` | Asks what the agent does and which tools it may use, then writes the agent file, validates it and gives you a prompt to dispatch it with |
| `create-hooks` | Turns a description, or the conventions of your repository, into a hook script and its settings entry, and tests both on sample payloads |
| `create-rules` | Writes a `.claude/rules` file from your conventions, and sends the ones a linter, hook or skill handles better there instead |
| `promptlint` | Writes or reviews a prompt for the Claude model that will run it, following Anthropic's prompting guide for that model |
| `humanizer` | Rewrites prose so it reads as if a person wrote it, and keeps every fact |
| `retrospective` | Reads the records of your past sessions, shows what failed, what it cost and why, writes a report, and proposes fixes that it makes only when you pick them |

## Install

```text
/plugin marketplace add rhawk117/rygentic
/plugin install cookbook@rygentic
```

The plugin needs [uv](https://docs.astral.sh/uv/) on PATH. The first run of a check downloads its pinned dependencies, and Python 3.15 if you don't have it.

`rygentic-usagetool` also downloads polars and numpy on first use (about 230 MB installed).
The scripts that `create-hooks` writes run with your own `python3`, version 3.12 or newer.

On native Windows the commands don't run, because they are shell scripts. Use WSL. claude.ai and Cowork don't install plugins that ship commands.

## What `retrospective` saves

Claude Code deletes transcripts after 30 days unless you change that setting, so the skill keeps its own records and compares with them later. It saves counts, times, session titles, the names of tools and programs, and file paths. It never saves the text of a prompt, a command or a file. The records and the reports stay in the plugin's data folder on your machine. To find the cause of a failure, Claude reads parts of the transcript itself, with likely secrets masked.

## Cost

`tune-skill-descriptions` and the evaluation step of `create-skill` start real Claude Code sessions on your account. Both skills show you an estimate and ask first.

## The commands

While the plugin is enabled, Claude can run these. Each README lists the options and exit codes.

| Command | What it works on |
| :-- | :-- |
| [`rygentic-skilltool`](../../packages/skilltool/README.md) | Skill directories, and which requests load a skill |
| [`rygentic-agenttool`](../../packages/agenttool/README.md) | Subagent files |
| [`rygentic-hooktool`](../../packages/hooktool/README.md) | Hook configuration, and hook scripts against sample payloads |
| [`rygentic-ruletool`](../../packages/ruletool/README.md) | Rule files, and all the instruction files of a project |
| [`rygentic-prosetool`](../../packages/prosetool/README.md) | Prose, for signs of AI writing |
| [`rygentic-usagetool`](../../packages/usagetool/README.md) | Claude Code session metadata, which it collects into a local store and analyzes |

## Working on this plugin

Every file in `bin` is a link to `scripts/run-tool.sh`, which picks the package from the name it was called by. `src` links to the packages in this repository, and Claude Code copies the linked files when it installs the plugin. Pre-commit hooks regenerate the requirements files from `uv.lock`.
