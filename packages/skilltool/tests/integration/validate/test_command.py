import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.errors import UnreadableReportError
from rygentic_core.findings import error, warning
from rygentic_skilltool.main import main

from packages.skilltool.tests.fakes import FakeValidator
from packages.skilltool.tests.skills import DESCRIPTION

if TYPE_CHECKING:
    from pathlib import Path

    from packages.skilltool.tests.skills import SkillRoot


def yaml_typed_frontmatter_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'frontmatter',
        [
            pytest.param(f'name: 2024-01-01\ndescription: {DESCRIPTION}\n', id='unquoted-date'),
            pytest.param(f'name: on\ndescription: {DESCRIPTION}\n', id='boolean-word'),
            pytest.param(
                f'name: demo-skill\ndescription: {DESCRIPTION}\n1: one\n', id='number-key'
            ),
        ],
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateCli:
    capsys: pytest.CaptureFixture[str]

    def run(
        self, skill_dir: Path, *options: str, validator: FakeValidator | None = None
    ) -> tuple[int, str, str]:
        argv = ('validate', str(skill_dir), *options)
        exit_code = main(argv, validator or FakeValidator())
        captured = self.capsys.readouterr()
        return exit_code, captured.out, captured.err


@pytest.fixture
def validate_cli(capsys: pytest.CaptureFixture[str]) -> ValidateCli:
    return ValidateCli(capsys=capsys)


@pytest.fixture
def unreadable_skill_md(skill_root: SkillRoot) -> Path:
    skill_md = skill_root.write().joinpath('SKILL.md')
    skill_md.chmod(0)
    if os.access(skill_md, os.R_OK):
        pytest.skip('this user can read a mode 000 file')

    return skill_md


class TestVerdict:
    other_name = f'name: other\ndescription: {DESCRIPTION}\n'

    def test_a_clean_skill_passes(self, validate_cli: ValidateCli, skill_root: SkillRoot) -> None:
        result = validate_cli.run(skill_root.write())

        assert result == (0, 'PASS demo-skill: 0 error(s), 0 warning(s)\n', '')

    def test_an_error_claude_reports_fails(
        self, validate_cli: ValidateCli, skill_root: SkillRoot
    ) -> None:
        validator = FakeValidator(findings=(error('name must be a string'),))

        exit_code, output, _ = validate_cli.run(skill_root.write(), validator=validator)

        assert exit_code == 1
        assert 'error: name must be a string' in output

    def test_an_error_of_the_own_checks_fails(
        self, validate_cli: ValidateCli, skill_root: SkillRoot
    ) -> None:
        exit_code, output, _ = validate_cli.run(skill_root.write(self.other_name))

        assert exit_code == 1
        assert 'FAIL demo-skill: 1 error(s)' in output

    def test_a_warning_fails_only_with_strict(
        self, validate_cli: ValidateCli, skill_root: SkillRoot
    ) -> None:
        skill_dir = skill_root.write()
        validator = FakeValidator(findings=(warning('no description'),))

        lenient, _, _ = validate_cli.run(skill_dir, validator=validator)
        strict, _, _ = validate_cli.run(skill_dir, '--strict', validator=validator)

        assert (lenient, strict) == (0, 1)

    @yaml_typed_frontmatter_cases()
    def test_a_value_or_key_yaml_does_not_read_as_text_is_one_error(
        self, validate_cli: ValidateCli, skill_root: SkillRoot, frontmatter: str
    ) -> None:
        exit_code, output, _ = validate_cli.run(skill_root.write(frontmatter))

        assert exit_code == 1
        assert 'FAIL demo-skill: 1 error(s), 0 warning(s)' in output


class TestNoVerdict:
    def assert_not_checked(self, result: tuple[int, str, str], reason: str) -> None:
        exit_code, output, problem = result

        assert (exit_code, output) == (2, '')
        assert reason in problem

    def test_a_missing_directory_exits_two(self, validate_cli: ValidateCli, tmp_path: Path) -> None:
        result = validate_cli.run(tmp_path.joinpath('missing'))

        self.assert_not_checked(result, 'is not a directory')

    def test_a_validator_that_cannot_run_exits_two(
        self, validate_cli: ValidateCli, skill_root: SkillRoot
    ) -> None:
        validator = FakeValidator(problem=UnreadableReportError(reason='not JSON'))

        result = validate_cli.run(skill_root.write(), validator=validator)

        self.assert_not_checked(result, 'no JSON report')

    def test_invalid_yaml_claude_accepted_exits_two(
        self, validate_cli: ValidateCli, skill_root: SkillRoot
    ) -> None:
        result = validate_cli.run(skill_root.write('description: [unclosed\n'))

        self.assert_not_checked(result, 'not valid YAML')

    def test_an_unreadable_skill_file_is_named(
        self, validate_cli: ValidateCli, unreadable_skill_md: Path
    ) -> None:
        result = validate_cli.run(unreadable_skill_md.parent)

        self.assert_not_checked(result, unreadable_skill_md.name)
