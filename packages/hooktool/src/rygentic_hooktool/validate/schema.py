"""The fields Claude Code documents for each kind of hook handler."""

from typing import Literal

import msgspec
from msgspec import UNSET, UnsetType

type OnFailure = Literal['continue', 'block']


class MatcherGroup(msgspec.Struct, frozen=True, kw_only=True):
    hooks: list[object]
    matcher: str | UnsetType = UNSET


class HookBase(
    msgspec.Struct,
    frozen=True,
    kw_only=True,
    forbid_unknown_fields=True,
    rename={
        'if_': 'if',
        'status_message': 'statusMessage',
        'on_failure': 'onFailure',
        'async_': 'async',
        'async_rewake': 'asyncRewake',
        'allowed_env_vars': 'allowedEnvVars',
        'continue_on_block': 'continueOnBlock',
    },
):
    if_: str | UnsetType = UNSET
    timeout: int | float | UnsetType = UNSET
    status_message: str | UnsetType = UNSET
    once: bool = False


class CommandHook(HookBase, frozen=True, tag='command', tag_field='type'):
    command: str
    args: list[str] | UnsetType = UNSET
    async_: bool = False
    async_rewake: bool = False
    shell: Literal['bash', 'powershell'] | UnsetType = UNSET
    on_failure: OnFailure | UnsetType = UNSET

    @property
    def runs_in_background(self) -> bool:
        return self.async_ or self.async_rewake


class HttpHook(HookBase, frozen=True, tag='http', tag_field='type'):
    url: str
    headers: dict[str, str] = msgspec.field(default_factory=dict)
    allowed_env_vars: list[str] = msgspec.field(default_factory=list)
    on_failure: OnFailure | UnsetType = UNSET

    @property
    def runs_in_background(self) -> bool:
        return False


class McpToolHook(HookBase, frozen=True, tag='mcp_tool', tag_field='type'):
    server: str
    tool: str
    input: dict[str, object] = msgspec.field(default_factory=dict)
    on_failure: OnFailure | UnsetType = UNSET

    @property
    def runs_in_background(self) -> bool:
        return False


class PromptHook(HookBase, frozen=True, tag='prompt', tag_field='type'):
    prompt: str
    model: str | UnsetType = UNSET
    continue_on_block: bool = False


class AgentHook(HookBase, frozen=True, tag='agent', tag_field='type'):
    prompt: str
    model: str | UnsetType = UNSET


type HookHandler = CommandHook | HttpHook | McpToolHook | PromptHook | AgentHook
