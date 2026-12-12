<div align="center">

# rygentic marketplace

[![License](https://img.shields.io/github/license/rhawk117/rygentic)](LICENSE)

</div>

______________________________________________________________________

A [Claude Code](https://code.claude.com/docs) plugin marketplace for AI-enabled software development.

## Plugins

| Plugin | What it does |
| :- | :- |
| [`terraform-harness`](https://github.com/rhawk117/cc-terraform-harness#readme) | Works on Terraform and IaC repositories: an MCP server, subagents, skills, terraform-ls, and hooks that format and check `.tf` files |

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
| :- | :- |
| `.claude-plugin/marketplace.json` | The marketplace manifest. Its version always matches `pyproject.toml` |
| `plugins` | One directory per plugin. Plugins with their own repository are git submodules |
| `packages/hooks` | The [Claude Code hooks](packages/hooks/README.md) used while working on this repository |
| `.claude/rules` | The Python and testing conventions |

## License

[MIT](LICENSE)
