from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_hooktool.validate.schema import (
    AgentHook,
    CommandHook,
    HookHandler,
    HttpHook,
    McpToolHook,
    PromptHook,
)

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

    from packages.hooktool.tests.hooks import Entry


@dataclass(slots=True, kw_only=True, frozen=True)
class DocumentedHandler:
    name: str
    raw: Entry
    kind: type[msgspec.Struct]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


@dataclass(slots=True, kw_only=True, frozen=True)
class RejectedHandler:
    name: str
    raw: Entry
    message: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def documented_handler_cases() -> pytest.MarkDecorator:
    command = DocumentedHandler(
        name='command',
        raw={
            'type': 'command',
            'command': 'x',
            'args': ['a'],
            'shell': 'bash',
            'async': True,
            'asyncRewake': True,
            'statusMessage': 'Checking',
            'onFailure': 'block',
        },
        kind=CommandHook,
    )
    http = DocumentedHandler(
        name='http',
        raw={
            'type': 'http',
            'url': 'https://x',
            'headers': {'A': 'b'},
            'allowedEnvVars': ['A'],
            'onFailure': 'continue',
        },
        kind=HttpHook,
    )
    mcp_tool = DocumentedHandler(
        name='mcp-tool',
        raw={
            'type': 'mcp_tool',
            'server': 's',
            'tool': 't',
            'input': {'k': 1},
            'onFailure': 'block',
        },
        kind=McpToolHook,
    )
    prompt = DocumentedHandler(
        name='prompt',
        raw={'type': 'prompt', 'prompt': 'p', 'model': 'm', 'continueOnBlock': True},
        kind=PromptHook,
    )
    agent = DocumentedHandler(
        name='agent',
        raw={'type': 'agent', 'prompt': 'p', 'if': 'Bash(git *)', 'once': True, 'timeout': 1.5},
        kind=AgentHook,
    )
    return pytest.mark.parametrize(
        'documented', [command.param, http.param, mcp_tool.param, prompt.param, agent.param]
    )


def rejected_handler_cases() -> pytest.MarkDecorator:
    no_type = RejectedHandler(
        name='no-type',
        raw={'command': 'x'},
        message='missing required field `type`',
    )
    no_command = RejectedHandler(
        name='no-command',
        raw={'type': 'command'},
        message='missing required field `command`',
    )
    no_tool = RejectedHandler(
        name='mcp-without-a-tool',
        raw={'type': 'mcp_tool', 'server': 's'},
        message='missing required field `tool`',
    )
    text_timeout = RejectedHandler(
        name='timeout-as-text',
        raw={'type': 'command', 'command': 'x', 'timeout': '10'},
        message=r'Expected `int \| float`',
    )
    other_shell = RejectedHandler(
        name='other-shell',
        raw={'type': 'command', 'command': 'x', 'shell': 'zsh'},
        message='Invalid enum value',
    )
    other_host = RejectedHandler(
        name='field-of-another-host',
        raw={'type': 'command', 'command': 'x', 'timeoutSec': 10},
        message='unknown field `timeoutSec`',
    )
    agent_flow = RejectedHandler(
        name='agent-with-continue-on-block',
        raw={'type': 'agent', 'prompt': 'p', 'continueOnBlock': True},
        message='unknown field `continueOnBlock`',
    )
    cases = [no_type, no_command, no_tool, text_timeout, other_shell, other_host, agent_flow]
    return pytest.mark.parametrize('rejected', [case.param for case in cases])


class TestHookHandler:
    @documented_handler_cases()
    def test_every_documented_field_is_accepted(self, documented: DocumentedHandler) -> None:
        assert type(msgspec.convert(documented.raw, HookHandler)) is documented.kind

    @rejected_handler_cases()
    def test_anything_else_is_rejected(self, rejected: RejectedHandler) -> None:
        with pytest.raises(msgspec.ValidationError, match=rejected.message):
            msgspec.convert(rejected.raw, HookHandler)
