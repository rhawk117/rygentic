# Rygentic Agenttool

Checks a Claude Code subagent file. It uses the `claude` on your `PATH`.

```text
uv run rygentic-agenttool validate .claude/agents/reviewer.md
```

`validate FILE` runs `claude plugin validate` on a copy of the file, then the checks it misses: the
frontmatter values that make Claude Code skip the agent, tool names, the model, and the XML sections
of the body. `--strict` also fails on warnings.

| Exit code | Meaning |
| :- | :- |
| 0 | The agent passes |
| 1 | The agent has errors, or warnings with `--strict` |
| 2 | The agent could not be checked |

A plugin agent is checked by the plugin rules: a file in an `agents/` directory outside `.claude`, or
anywhere below the `agents/` directory of a plugin that has a manifest.

The body needs these sections, in this order: `<role>`, `<context>`, `<workflow>`, `<constraints>`,
`<output_format>` and `<verification>`. `<examples>`, `<escalation>` and `<tools_guidance>` are
optional.
