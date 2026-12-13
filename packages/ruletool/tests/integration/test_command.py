from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.files import write_files
from rygentic_ruletool.main import main

from packages.ruletool.tests.rules import SOUND_RULE, scoped_to, write_sections

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(slots=True, kw_only=True, frozen=True)
class RuleCli:
    root: Path
    capsys: pytest.CaptureFixture[str]

    def validate(self, name: str, *options: str) -> tuple[int, str, str]:
        exit_code = main(('validate', str(self.root.joinpath(name)), *options))
        captured = self.capsys.readouterr()
        return exit_code, captured.out, captured.err


@pytest.fixture
def rule_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> RuleCli:
    write_files(
        tmp_path,
        {
            'sound.md': SOUND_RULE,
            'every-file.md': f'{scoped_to("**")}{write_sections()}',
            'plain.md': '# Python\n\n- Use type hints.\n',
            'clean/AGENTS.md': '- Test: `npm test`\n',
            'clean/CLAUDE.md': '@AGENTS.md\n',
            'clean/.claude/rules/api.md': f'{scoped_to("src/**/*.ts")}# API\n',
            'dirty/AGENTS.md': '- Test: `npm test`\n- Indentation: 2 spaces\n',
            'dirty/CLAUDE.md': '- Test: `pnpm test`\n',
            'dirty/.claude/rules/api.md': '- Test: `make test`\n',
        },
    )
    tmp_path.joinpath('undecodable.md').write_bytes(b'\xff\xfe\x00bad')
    return RuleCli(root=tmp_path, capsys=capsys)


class TestRuleFile:
    def test_a_sound_rule_passes(self, rule_cli: RuleCli) -> None:
        assert rule_cli.validate('sound.md') == (
            0,
            'PASS sound.md: 0 error(s), 0 warning(s)\n',
            '',
        )

    def test_a_rule_without_sections_fails(self, rule_cli: RuleCli) -> None:
        exit_code, output, _ = rule_cli.validate('plain.md')

        assert exit_code == 1
        assert 'error: required section <scope> is missing' in output
        assert output.splitlines()[-1] == 'FAIL plain.md: 5 error(s), 0 warning(s)'

    def test_a_warning_fails_only_with_strict(self, rule_cli: RuleCli) -> None:
        assert rule_cli.validate('every-file.md')[0] == 0
        assert rule_cli.validate('every-file.md', '--strict')[0] == 1


class TestProject:
    def test_a_clean_project_passes_with_strict(self, rule_cli: RuleCli) -> None:
        exit_code, output, _ = rule_cli.validate('clean', '--strict')

        assert exit_code == 0
        assert output.splitlines()[-1] == 'PASS clean: 0 error(s), 0 warning(s), 1 info'

    def test_every_kind_of_problem_is_reported(self, rule_cli: RuleCli) -> None:
        exit_code, output, _ = rule_cli.validate('dirty', '--strict')

        assert exit_code == 1
        assert 'info: .claude/rules/api.md: no paths frontmatter' in output
        assert 'warning: AGENTS.md:2: mentions indentation' in output
        assert 'warning: .claude/rules/api.md:1: multiple test commands' in output
        assert 'warning: AGENTS.md: a CLAUDE.md exists' in output
        assert output.splitlines()[-1] == 'FAIL dirty: 0 error(s), 3 warning(s), 1 info'


class TestNoVerdict:
    def assert_not_checked(self, result: tuple[int, str, str], reason: str) -> None:
        exit_code, output, problem = result

        assert (exit_code, output) == (2, '')
        assert reason in problem

    def test_a_missing_path_exits_two(self, rule_cli: RuleCli) -> None:
        self.assert_not_checked(rule_cli.validate('absent.md'), 'is not a file or a directory')

    def test_a_file_that_is_not_text_exits_two(self, rule_cli: RuleCli) -> None:
        self.assert_not_checked(rule_cli.validate('undecodable.md'), 'could not read')
