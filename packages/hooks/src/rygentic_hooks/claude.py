"""Claude Code hook payloads, tool calls and outputs, each a union msgspec resolves by its tag."""

from typing import Literal, Self, cast, get_args

import msgspec

type HookEvent = Literal['PreToolUse', 'PostToolUse', 'Stop']
type PermissionDecision = Literal['allow', 'ask', 'defer', 'deny']
type ToolArguments = dict[str, object]


class EventPayload(
    msgspec.Struct, frozen=True, kw_only=True, tag_field='hook_event_name', tag=True
): ...


class PreToolUse(EventPayload, frozen=True, kw_only=True):
    tool_name: str
    tool_input: ToolArguments


class PostToolUse(EventPayload, frozen=True, kw_only=True):
    tool_name: str
    tool_input: ToolArguments


class Stop(EventPayload, frozen=True, kw_only=True):
    stop_hook_active: bool = False
    scratchpad_dir: str | None = None


type ToolPayload = PreToolUse | PostToolUse
type HookPayload = PreToolUse | PostToolUse | Stop


def decode_payload(body: bytes) -> HookPayload:
    return msgspec.json.decode(body, type=HookPayload)


class WriteInput(msgspec.Struct, frozen=True, kw_only=True):
    file_path: str
    content: str


class EditInput(msgspec.Struct, frozen=True, kw_only=True):
    file_path: str
    old_string: str
    new_string: str


class ReadInput(msgspec.Struct, frozen=True, kw_only=True):
    file_path: str


class ToolCall(msgspec.Struct, frozen=True, kw_only=True, tag_field='tool_name', tag=True): ...


class Write(ToolCall, frozen=True, kw_only=True):
    tool_input: WriteInput


class Edit(ToolCall, frozen=True, kw_only=True):
    tool_input: EditInput


class Read(ToolCall, frozen=True, kw_only=True):
    tool_input: ReadInput


type FileToolCall = Write | Edit | Read


def read_file_tool_call(payload: ToolPayload) -> FileToolCall | None:
    tool_names = [call_type.__name__ for call_type in get_args(FileToolCall.__value__)]
    if payload.tool_name not in tool_names:
        return None

    call = msgspec.convert(payload, type=FileToolCall, from_attributes=True)
    return cast('FileToolCall', call)


def join_text(first: str, second: str) -> str:
    return f'{first}\n\n{second}'


class EventOutput(
    msgspec.Struct, frozen=True, kw_only=True, rename='camel', tag_field='hookEventName'
): ...


class PreToolUseOutput(EventOutput, frozen=True, kw_only=True, tag='PreToolUse'):
    permission_decision: PermissionDecision
    permission_decision_reason: str

    @property
    def strictness(self) -> int:
        return ('allow', 'ask', 'defer', 'deny').index(self.permission_decision)

    def merge(self, later: Self) -> Self:
        if self.strictness > later.strictness:
            return self

        if self.strictness < later.strictness:
            return later

        reason = join_text(self.permission_decision_reason, later.permission_decision_reason)
        return msgspec.structs.replace(self, permission_decision_reason=reason)


class PostToolUseOutput(EventOutput, frozen=True, kw_only=True, tag='PostToolUse'):
    additional_context: str

    def merge(self, later: Self) -> Self:
        context = join_text(self.additional_context, later.additional_context)
        return msgspec.structs.replace(self, additional_context=context)


class StopOutput(EventOutput, frozen=True, kw_only=True, tag='Stop'):
    additional_context: str

    def merge(self, later: Self) -> Self:
        context = join_text(self.additional_context, later.additional_context)
        return msgspec.structs.replace(self, additional_context=context)


type HookOutput = PreToolUseOutput | PostToolUseOutput | StopOutput


class HookResponse(msgspec.Struct, frozen=True, kw_only=True, rename='camel'):
    hook_specific_output: HookOutput
