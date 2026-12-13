import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_agenttool.main import main
from rygentic_core.errors import UnreadableReportError
from rygentic_core.findings import error, warning

from packages.agenttool.tests.agents import DESCRIPTION, agent_text
from packages.agenttool.tests.fakes import FakeValidator

if TYPE_CHECKING:
    from pathlib import Path

    from packages.agenttool.tests.agents import AgentRoot

INHERITS_TOOLS = agent_text(f'name: demo-agent\ndescription: {DESCRIPTION}\n')
UNCLOSED_LIST = agent_text('name: demo-agent\ndescription: [unclosed\n')


def no_frontmatter_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('Notes about agents.\n', id='no-block'),
            pytest.param(f'\n{agent_text()}', id='text-before-the-block'),
            pytest.param('---\nname: demo-agent\n\nText.\n', id='block-never-closed'),
        ],
    )


def yaml_typed_frontmatter_cases() -> pytest.MarkDecorator:
    rest = f'description: {DESCRIPTION}\ntools: Read\n'
    return pytest.mark.parametrize(
        'frontmatter',
        [
            pytest.param(f'name: 2024-01-01\n{rest}', id='unquoted-date'),
            pytest.param(f'name: on\n{rest}', id='boolean-word'),
            pytest.param(f'name: demo-agent\n1: one\n{rest}', id='number-key'),
        ],
    )


def not_markdown_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'name',
        [
            pytest.param('agent.txt', id='other-suffix'),
            pytest.param('missing.md', id='missing'),
            pytest.param('.', id='directory'),
        ],
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateCli:
    capsys: pytest.CaptureFixture[str]

    def run(
        self, path: Path, *options: str, validator: FakeValidator | None = None
    ) -> tuple[int, str, str]:
        exit_code = main(('validate', str(path), *options), validator or FakeValidator())
        captured = self.capsys.readouterr()
        return exit_code, captured.out, captured.err


@pytest.fixture
def validate_cli(capsys: pytest.CaptureFixture[str]) -> ValidateCli:
    return ValidateCli(capsys=capsys)


@pytest.fixture
def text_file(tmp_path: Path) -> Path:
    path = tmp_path.joinpath('agent.txt')
    path.write_text(agent_text(), encoding='utf-8')
    return path


@pytest.fixture
def unreadable_agent(agent_root: AgentRoot) -> Path:
    path = agent_root.write(agent_text())
    path.chmod(0)
    if os.access(path, os.R_OK):
        pytest.skip('this user can read a mode 000 file')

    return path


class TestVerdict:
    def test_a_clean_agent_passes(self, validate_cli: ValidateCli, agent_root: AgentRoot) -> None:
        result = validate_cli.run(agent_root.write(agent_text()))

        assert result == (0, 'PASS demo-agent.md: 0 error(s), 0 warning(s)\n', '')

    def test_a_warning_fails_only_with_strict(
        self, validate_cli: ValidateCli, agent_root: AgentRoot
    ) -> None:
        path = agent_root.write(INHERITS_TOOLS)

        assert validate_cli.run(path)[0] == 0
        assert validate_cli.run(path, '--strict')[0] == 1

    def test_what_claude_reports_comes_first(
        self, validate_cli: ValidateCli, agent_root: AgentRoot
    ) -> None:
        validator = FakeValidator(findings=(warning('reported by claude'),))

        _, output, _ = validate_cli.run(agent_root.write(INHERITS_TOOLS), validator=validator)

        assert output.index('reported by claude') < output.index('inherits every tool')

    def test_yaml_claude_rejected_gets_no_second_opinion(
        self, validate_cli: ValidateCli, agent_root: AgentRoot
    ) -> None:
        validator = FakeValidator(findings=(error('YAML frontmatter failed to parse'),))

        exit_code, output, _ = validate_cli.run(
            agent_root.write(UNCLOSED_LIST), validator=validator
        )

        assert exit_code == 1
        assert 'FAIL demo-agent.md: 1 error(s), 0 warning(s)' in output

    @no_frontmatter_cases()
    def test_a_project_agent_without_frontmatter_fails(
        self, validate_cli: ValidateCli, agent_root: AgentRoot, text: str
    ) -> None:
        exit_code, output, _ = validate_cli.run(agent_root.write(text))

        assert exit_code == 1
        assert 'error: no frontmatter block' in output

    def test_a_plugin_agent_without_frontmatter_is_left_to_claude(
        self, validate_cli: ValidateCli, agent_root: AgentRoot
    ) -> None:
        exit_code, output, _ = validate_cli.run(agent_root.write('Notes.\n', 'plugin/agents'))

        assert (exit_code, output) == (0, 'PASS demo-agent.md: 0 error(s), 0 warning(s)\n')

    @yaml_typed_frontmatter_cases()
    def test_a_value_or_key_yaml_does_not_read_as_text_is_one_error(
        self, validate_cli: ValidateCli, agent_root: AgentRoot, frontmatter: str
    ) -> None:
        exit_code, output, _ = validate_cli.run(agent_root.write(agent_text(frontmatter)))

        assert exit_code == 1
        assert 'FAIL demo-agent.md: 1 error(s), 0 warning(s)' in output


class TestNoVerdict:
    def assert_not_checked(self, result: tuple[int, str, str], reason: str) -> None:
        exit_code, output, problem = result

        assert (exit_code, output) == (2, '')
        assert reason in problem

    @not_markdown_cases()
    @pytest.mark.usefixtures('text_file')
    def test_a_path_that_is_not_a_markdown_file_exits_two(
        self, validate_cli: ValidateCli, tmp_path: Path, name: str
    ) -> None:
        self.assert_not_checked(validate_cli.run(tmp_path.joinpath(name)), 'is not a .md file')

    def test_an_unreadable_file_is_named(
        self, validate_cli: ValidateCli, unreadable_agent: Path
    ) -> None:
        self.assert_not_checked(validate_cli.run(unreadable_agent), str(unreadable_agent))

    def test_invalid_yaml_claude_accepted_exits_two(
        self, validate_cli: ValidateCli, agent_root: AgentRoot
    ) -> None:
        result = validate_cli.run(agent_root.write(UNCLOSED_LIST))

        self.assert_not_checked(result, 'not valid YAML')

    def test_a_validator_that_cannot_run_exits_two(
        self, validate_cli: ValidateCli, agent_root: AgentRoot
    ) -> None:
        validator = FakeValidator(problem=UnreadableReportError(reason='not JSON'))

        result = validate_cli.run(agent_root.write(agent_text()), validator=validator)

        self.assert_not_checked(result, 'no JSON report')
