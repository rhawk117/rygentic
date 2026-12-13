# Rygentic Ruletool

Checks Claude Code rule files, and audits the instruction files of a project.

```text
uv run rygentic-ruletool validate .claude/rules/python.md
uv run rygentic-ruletool validate .
```

`validate FILE` checks one rule: the `paths` globs, the length, and the XML sections of the body.
The body needs these sections, in this order: `<scope>`, `<conventions>`, `<examples>`,
`<anti_patterns>` and `<verification>`. `<rationale>` is optional.

`validate DIRECTORY` reads the `CLAUDE.md` and `AGENTS.md` files at the root of a project and every
rule in `.claude/rules`. It checks the frontmatter of each rule, not its sections, and reports:

- files that are too long
- conventions that a formatter or linter enforces
- file references that do not say what the file holds
- two commands for the same job
- an `AGENTS.md` that Claude Code does not read because a `CLAUDE.md` exists
- rules and imports that load in every session

Rules in a symlinked directory are read too. `--strict` also fails on warnings.

| Exit code | Meaning |
| :- | :- |
| 0 | The rule or project passes |
| 1 | It has errors, or warnings with `--strict` |
| 2 | It could not be checked |
