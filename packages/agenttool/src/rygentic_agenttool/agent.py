"""Checks one agent file: Claude Code's validation first, then the checks it misses."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_core.errors import UnparsedFrontmatterError
from rygentic_core.files import MANIFEST_PATH, plugin_texts, read_text_file, staged_files
from rygentic_core.findings import count_level, error
from rygentic_core.frontmatter import split_frontmatter

from rygentic_agenttool.body import check_body
from rygentic_agenttool.errors import NotMarkdownFileError
from rygentic_agenttool.fields import check_fields, check_quoting
from rygentic_agenttool.text import parse_agent_text

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_core.findings import Finding
    from rygentic_core.validator import PluginValidator

PROJECT_AGENTS = '.claude/agents'
NO_FRONTMATTER_BLOCK = (
    'no frontmatter block: the file must start with a --- line and close the block with '
    'another --- line, or Claude Code treats it as documentation and does not load it'
)


@dataclass(slots=True, kw_only=True, frozen=True)
class AgentFile:
    path: Path
    text: str
    plugin: bool


def is_agents_root_of_plugin(directory: Path) -> bool:
    manifest = directory.parent.joinpath(MANIFEST_PATH)
    return directory.name == 'agents' and manifest.is_file()


def is_plugin_agent(path: Path) -> bool:
    directory = path.resolve().parent
    if directory.name == 'agents' and directory.parent.name != '.claude':
        return True

    return any(map(is_agents_root_of_plugin, (directory, *directory.parents)))


def read_agent_file(path: Path) -> AgentFile:
    if path.suffix != '.md' or not path.is_file():
        raise NotMarkdownFileError(path=path)

    return AgentFile(path=path, text=read_text_file(path), plugin=is_plugin_agent(path))


async def run_builtin(agent: AgentFile, validator: PluginValidator) -> list[Finding]:
    name = agent.path.name
    if agent.plugin:
        with staged_files(plugin_texts({f'agents/{name}': agent.text})) as root:
            return await validator.validate(root, include_manifest=False)

    with staged_files({f'{PROJECT_AGENTS}/{name}': agent.text}) as root:
        return await validator.validate(root.joinpath(PROJECT_AGENTS), include_manifest=False)


def check_agent(agent: AgentFile, *, builtin_errored: bool = False) -> list[Finding]:
    block = split_frontmatter(agent.text)
    if block is None:
        return [] if agent.plugin else [error(NO_FRONTMATTER_BLOCK)]

    parsed = parse_agent_text(block)
    markdown = parsed.markdown
    if markdown.yaml_problem is not None and not builtin_errored:
        raise UnparsedFrontmatterError(path=agent.path, reason=markdown.yaml_problem)

    findings: list[Finding] = []
    if markdown.key_problem is not None:
        findings.append(error(markdown.key_problem))

    if markdown.fields is not None:
        fields = markdown.fields
        findings += check_fields(fields, plugin=agent.plugin, builtin_errored=builtin_errored)

    return [*findings, *check_quoting(parsed), *check_body(block.body)]


async def validate_agent(agent: AgentFile, validator: PluginValidator) -> list[Finding]:
    builtin = await run_builtin(agent, validator)
    builtin_errored = count_level(builtin, 'error') > 0
    return [*builtin, *check_agent(agent, builtin_errored=builtin_errored)]
