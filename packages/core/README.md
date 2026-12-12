# Rygentic Core

The validation pieces that every rygentic tool shares.

| Module | Contents |
| :- | :- |
| `findings` | `Finding`, the `error()` and `warning()` builders, and the report printed for one target |
| `frontmatter` | Splits a Markdown file into its YAML frontmatter and its body, byte for byte |
| `validator` | Runs `claude plugin validate` and reads its findings |
| `errors` | What is raised when a target cannot be checked at all |
