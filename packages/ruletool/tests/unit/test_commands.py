from rygentic_core.findings import warning
from rygentic_ruletool.commands import check_commands

from packages.ruletool.tests.rules import instruction_file


class TestCheckCommands:
    claude_md = instruction_file('CLAUDE.md', '# P\n\n- Test: `pnpm   test`\n')
    agents_md = instruction_file('AGENTS.md', '- `npm test`\n- Build: `make build`\n')
    fenced = instruction_file('CLAUDE.local.md', '```\n`yarn test`\n```\n')

    def test_two_commands_for_one_job_are_one_warning(self) -> None:
        assert check_commands([self.claude_md, self.agents_md]) == [
            warning(
                'AGENTS.md:1: multiple test commands across always-on files: `npm test`, '
                '`pnpm test`; pick one or scope each'
            )
        ]

    def test_the_same_command_twice_is_not_a_conflict(self) -> None:
        assert check_commands([self.claude_md, self.claude_md]) == []

    def test_a_command_in_fenced_code_does_not_count(self) -> None:
        assert check_commands([self.claude_md, self.fenced]) == []
