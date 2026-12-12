"""Builds agent files for the tests."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_agenttool.body import AGENT_LAYOUT

if TYPE_CHECKING:
    from pathlib import Path

DESCRIPTION = 'Reviews code for defects. Use when the user asks for a code review.'
BODY = ''.join(f'<{name}>\nText.\n</{name}>\n\n' for name in AGENT_LAYOUT.required)
FRONTMATTER = f'name: demo-agent\ndescription: {DESCRIPTION}\ntools: Read, Grep\n'
PROJECT_AGENTS = '.claude/agents'


def agent_text(frontmatter: str = FRONTMATTER, body: str = BODY) -> str:
    return f'---\n{frontmatter}---\n{body}'


@dataclass(slots=True, kw_only=True, frozen=True)
class AgentRoot:
    root: Path

    def write(self, text: str, directory: str = PROJECT_AGENTS) -> Path:
        path = self.root.joinpath(directory, 'demo-agent.md')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path
