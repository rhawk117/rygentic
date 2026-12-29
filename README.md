<div align="center">

# rygentic marketplace

[![CI](https://img.shields.io/github/actions/workflow/status/rhawk117/rygentic/ci.yml?event=pull_request&label=CI&logo=githubactions&logoColor=white)](https://github.com/rhawk117/rygentic/actions/workflows/ci.yml)
[![Supply chain](https://img.shields.io/github/actions/workflow/status/rhawk117/rygentic/weekly-security-scan.yml?label=supply%20chain&logo=githubactions&logoColor=white)](https://github.com/rhawk117/rygentic/actions/workflows/weekly-security-scan.yml)
[![License](https://img.shields.io/github/license/rhawk117/rygentic)](LICENSE)

[![Claude Code marketplace](https://img.shields.io/badge/Claude%20Code-marketplace-D97757?logo=claude&logoColor=white)](https://code.claude.com/docs/en/plugin-marketplaces)
[![Marketplace version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frhawk117%2Frygentic%2Fmain%2F.claude-plugin%2Fmarketplace.json&query=%24.version&prefix=v&label=version&color=D97757)](.claude-plugin/marketplace.json)
[![Plugins](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Frhawk117%2Frygentic%2Fmain%2F.claude-plugin%2Fmarketplace.json&query=%24.plugins.length&label=plugins&color=6E56CF)](#plugins)

[![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![ty](https://img.shields.io/badge/types-ty-261230)](https://github.com/astral-sh/ty)
[![prek](https://img.shields.io/badge/prek-enabled-F5A623)](https://github.com/j178/prek)

</div>

______________________________________________________________________

A [Claude Code](https://code.claude.com/docs) plugin marketplace for AI-enabled software development.

## Plugins

| Plugin | What it does |
| :----------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------- |
| [`terraform-harness`](https://github.com/rhawk117/cc-terraform-harness#readme) | Works on Terraform and IaC repositories: an MCP server, subagents, skills, terraform-ls, and hooks that format and check `.tf` files |
| [`cookbook`](plugins/cookbook/README.md) | Skills for building Claude Code skills, subagents, hooks and rules, tuning when skills trigger, cleaning up prompts and prose, and finding what goes wrong in your past sessions, with the command-line checks they run |
| [`hudmaxx`](https://github.com/rhawk117/hudmaxx#readme) | A heads-up display mod: a status line, usage gauges, a tools box, reply cards and agent rows, with warnings about context, cache, loop and usage pace problems |
| [`python-agent-tools`](https://github.com/rhawk117/cc-python-tools#readme) | Works on Python projects managed by uv: skills that design, write, review, test and upgrade code through small worker agents, MCP servers for standard library docs and code facts, and hooks that ask before risky edits |
| [`recontext`](https://github.com/rhawk117/recontext#readme) | A context management mod: tells Claude what its context costs, lets it clear the context itself with a note it writes, puts your own messages back after every clear and compaction, and holds back built-in tools you don't use |
| [`red-thread`](https://github.com/rhawk117/red-thread#readme) | Investigates before you build: research by scouts that cite every claim and stop for your go-ahead, debugging to a confirmed cause, and plans of tickets and epics that become GitHub issues |

## Install

Add the marketplace in Claude Code, then install a plugin from it:

```text
/plugin marketplace add rhawk117/rygentic
/plugin install terraform-harness@rygentic
```

Each plugin's README lists the tools it needs.

Plugins can run commands on your machine. Read the [security policy](SECURITY.md) before you enable one.

## Development

[CONTRIBUTING.md](CONTRIBUTING.md) covers the setup, how plugins are added and updated, and how the marketplace is versioned.

| Path | Contents |
| :-------------------------------- | :-------------------------------------------------------------------------------------- |
| `.claude-plugin/marketplace.json` | The marketplace manifest. Its version always matches `pyproject.toml` |
| `plugins` | One directory per plugin. Plugins with their own repository are git submodules |
| `packages/core` | The [validation pieces](packages/core/README.md) the other packages share |
| `packages/skilltool` | The [skill checks and trigger tuning](packages/skilltool/README.md) |
| `packages/agenttool` | The [subagent checks](packages/agenttool/README.md) |
| `packages/hooktool` | The [hook checks and hook tests](packages/hooktool/README.md) |
| `packages/ruletool` | The [rule checks and instruction audit](packages/ruletool/README.md) |
| `packages/prosetool` | The [AI-prose detector](packages/prosetool/README.md) |
| `packages/usagetool` | The [session usage analysis](packages/usagetool/README.md) |
| `.claude/rules` | The Python and testing conventions |

## License

[MIT](LICENSE)
