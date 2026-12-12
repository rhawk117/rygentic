# Rygentic Core

The validation pieces that every rygentic tool shares.

| Module | Contents |
| :- | :- |
| `findings` | `Finding`, the `error()` and `warning()` builders, and the report printed for one target |
| `frontmatter` | Splits a Markdown file into its YAML frontmatter and its body, byte for byte |
| `validator` | Runs `claude plugin validate` and reads its findings |
| `sections` | Checks that the XML sections of a body are balanced, present and in order |
| `fences` | Finds the lines that are not inside a fenced code block |
| `files` | Reads a file to check, and stages copies of files for Claude Code |
| `cli` | What the command lines share: the handler type, and printing a verdict with its exit code |
| `errors` | What is raised when a target cannot be checked at all |
