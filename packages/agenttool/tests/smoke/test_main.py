import shutil
from typing import TYPE_CHECKING

import pytest
from rygentic_agenttool.main import main

from packages.agenttool.tests.agents import agent_text

if TYPE_CHECKING:
    from packages.agenttool.tests.agents import AgentRoot


def agents_directory_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'directory',
        [
            pytest.param('.claude/agents', id='project'),
            pytest.param('plugin/agents', id='plugin'),
        ],
    )


@pytest.fixture
def claude_on_path() -> None:
    if shutil.which('claude') is None:
        pytest.skip('Claude Code is not installed')


@pytest.mark.usefixtures('claude_on_path')
class TestValidateWithClaude:
    unclosed_quote = agent_text('name: demo-agent\ndescription: "unclosed\n')

    @agents_directory_cases()
    def test_claude_reports_yaml_it_cannot_parse_and_nothing_about_the_staged_plugin(
        self, agent_root: AgentRoot, capsys: pytest.CaptureFixture[str], directory: str
    ) -> None:
        assert main(['validate', str(agent_root.write(self.unclosed_quote, directory))]) == 1

        output = capsys.readouterr().out
        assert 'YAML frontmatter failed to parse' in output
        assert 'plugin.json' not in output

    @agents_directory_cases()
    def test_a_clean_agent_passes(
        self, agent_root: AgentRoot, capsys: pytest.CaptureFixture[str], directory: str
    ) -> None:
        assert main(['validate', str(agent_root.write(agent_text(), directory))]) == 0
        assert 'PASS demo-agent.md' in capsys.readouterr().out
