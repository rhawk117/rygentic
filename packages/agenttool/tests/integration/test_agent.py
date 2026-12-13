from typing import TYPE_CHECKING

import pytest
from rygentic_agenttool.agent import is_plugin_agent, read_agent_file, validate_agent
from rygentic_core.files import MANIFEST_PATH, write_files

from packages.agenttool.tests.agents import agent_text
from packages.agenttool.tests.fakes import FakeValidator, StagedTarget

if TYPE_CHECKING:
    from pathlib import Path

    from packages.agenttool.tests.agents import AgentRoot


def project_directory_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'directory',
        [
            pytest.param('.claude/agents', id='project-agents'),
            pytest.param('.claude/agents/review', id='project-subdirectory'),
            pytest.param('notes', id='unrelated-directory'),
            pytest.param('docs/agents/.claude', id='claude-below-agents'),
            pytest.param('docs/agents/review', id='agents-without-a-manifest'),
        ],
    )


@pytest.fixture
def validator() -> FakeValidator:
    return FakeValidator()


@pytest.fixture
def nested_plugin_agent(agent_root: AgentRoot) -> Path:
    write_files(agent_root.root, {f'plugin/{MANIFEST_PATH}': '{"name": "demo"}'})
    return agent_root.write(agent_text(), 'plugin/agents/review')


@pytest.fixture
def agent_beside_a_sibling(agent_root: AgentRoot) -> Path:
    path = agent_root.write(agent_text())
    path.with_name('sibling.md').write_text('no frontmatter\n', encoding='utf-8')
    return path


class TestValidateAgent:
    async def test_a_project_agent_is_staged_alone_under_claude_agents(
        self, agent_beside_a_sibling: Path, validator: FakeValidator
    ) -> None:
        agent = read_agent_file(agent_beside_a_sibling)

        assert await validate_agent(agent, validator) == []
        assert validator.targets == [StagedTarget(name='agents', files=('demo-agent.md',))]

    async def test_a_plugin_agent_is_staged_inside_a_plugin(
        self, nested_plugin_agent: Path, validator: FakeValidator
    ) -> None:
        agent = read_agent_file(nested_plugin_agent)

        assert await validate_agent(agent, validator) == []
        assert [target.files for target in validator.targets] == [
            (MANIFEST_PATH, 'agents/demo-agent.md')
        ]


class TestIsPluginAgent:
    @project_directory_cases()
    def test_a_file_outside_a_plugin_is_a_project_agent(
        self, agent_root: AgentRoot, directory: str
    ) -> None:
        assert not is_plugin_agent(agent_root.write(agent_text(), directory))

    def test_an_agents_directory_outside_claude_belongs_to_a_plugin(
        self, agent_root: AgentRoot
    ) -> None:
        assert is_plugin_agent(agent_root.write(agent_text(), 'plugin/agents'))

    @pytest.mark.regression
    def test_a_subdirectory_of_a_plugin_s_agents_belongs_to_the_plugin(
        self, nested_plugin_agent: Path
    ) -> None:
        assert is_plugin_agent(nested_plugin_agent)
