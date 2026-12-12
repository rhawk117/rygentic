"""Validates the agent template of the create-subagent skill."""

from typing import TYPE_CHECKING

import pytest
from rygentic_agenttool.main import main

from packages.agenttool.tests.fakes import FakeValidator

if TYPE_CHECKING:
    from pathlib import Path

    from packages.agenttool.tests.agents import AgentRoot


def agent_directory_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'directory',
        [
            pytest.param('.claude/agents', id='project'),
            pytest.param('my-plugin/agents', id='plugin'),
        ],
    )


@pytest.fixture
def filled_template(repository_root: Path) -> str:
    skill = repository_root.joinpath('plugins', 'vibe-code', 'skills', 'create-subagent')
    template = skill.joinpath('assets', 'agent.template.md').read_text(encoding='utf-8')
    return template.replace('NAME', 'demo-agent').replace('MODEL', 'sonnet')


class TestAgentTemplate:
    @agent_directory_cases()
    def test_a_filled_template_passes_strict_validation(
        self, agent_root: AgentRoot, filled_template: str, directory: str
    ) -> None:
        path = agent_root.write(filled_template, directory)

        assert main(('validate', str(path), '--strict'), FakeValidator()) == 0
