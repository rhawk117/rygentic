<div align="center">

# rygentic marketplace

[![License](https://img.shields.io/github/license/rhawk117/rygentic)](LICENSE)

</div>

______________________________________________________________________

A [Claude Code](https://code.claude.com/docs) plugin marketplace for AI-enabled software development.

> [!NOTE]
> The marketplace has no plugins yet. The first ones are on their way.

## Install

Add the marketplace in Claude Code, then browse its plugins with `/plugin`:

```text
/plugin marketplace add rhawk117/rygentic
```

Plugins can run commands on your machine. Read the [security policy](SECURITY.md) before you enable one.

## Development

You need [uv](https://docs.astral.sh/uv/) and `jq`. The setup script installs the git hooks and syncs the dependencies:

```bash
bash scripts/setup.sh
```

Run the checks before you open a pull request:

```bash
uv run prek run --all-files
uv run pytest
```

| Path | Contents |
| :- | :- |
| `.claude-plugin/marketplace.json` | The marketplace manifest. Its version always matches `pyproject.toml` |
| `packages/hooks` | The [Claude Code hooks](packages/hooks/README.md) used while working on this repository |
| `.claude/rules` | The Python and testing conventions |

## License

[MIT](LICENSE)
