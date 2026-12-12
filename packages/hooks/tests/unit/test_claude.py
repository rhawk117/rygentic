from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_hooks.claude import (
    Edit,
    HookResponse,
    PostToolUse,
    PostToolUseOutput,
    PreToolUse,
    PreToolUseOutput,
    Read,
    Stop,
    StopOutput,
    Write,
    decode_payload,
    read_file_tool_call,
)

if TYPE_CHECKING:
    from rygentic_hooks.claude import (
        FileToolCall,
        HookOutput,
        HookPayload,
    )

json_scalars = st.none() | st.booleans() | st.integers(-(2**53), 2**53) | st.text()
json_values = json_scalars | st.lists(json_scalars) | st.dictionaries(st.text(), json_scalars)
tool_inputs = st.dictionaries(st.text(), json_values)
payloads = (
    st.builds(Stop)
    | st.builds(PreToolUse, tool_input=tool_inputs)
    | st.builds(PostToolUse, tool_input=tool_inputs)
)
permissions = st.builds(PreToolUseOutput)
contexts = st.builds(PostToolUseOutput)
outputs = permissions | contexts | st.builds(StopOutput)


class TestDecodePayload:
    unknown_events = st.text().map('Unknown{}'.format)
    unknown_fields = st.dictionaries(st.text().map('extra_{}'.format), json_values)

    @given(payload=payloads, unknown=unknown_fields)
    def test_the_event_name_selects_the_payload_type(
        self, payload: HookPayload, unknown: dict[str, object]
    ) -> None:
        body = msgspec.json.encode(unknown | msgspec.to_builtins(payload))
        assert decode_payload(body) == payload

    def assert_rejected(self, fields: dict[str, object]) -> None:
        with pytest.raises(msgspec.ValidationError, match='hook_event_name'):
            decode_payload(msgspec.json.encode(fields))

    @pytest.mark.regression
    @given(fields=unknown_fields)
    @example(fields={}).via('a payload without an event name was accepted')
    def test_a_payload_without_an_event_is_rejected(self, fields: dict[str, object]) -> None:
        self.assert_rejected(fields)

    @given(event=unknown_events)
    def test_an_unknown_event_is_rejected(self, event: str) -> None:
        self.assert_rejected({'hook_event_name': event})


class TestReadFileToolCall:
    calls = st.builds(Write) | st.builds(Edit) | st.builds(Read)
    mcp_payloads = st.builds(
        PreToolUse,
        tool_name=st.text().map('mcp__{}'.format),
        tool_input=tool_inputs,
    )

    @given(call=calls)
    def test_the_tool_name_selects_the_call_type(self, call: FileToolCall) -> None:
        payload = msgspec.convert(msgspec.to_builtins(call), type=dict[str, object])
        tagged = msgspec.json.encode({'hook_event_name': 'PreToolUse', **payload})
        decoded = decode_payload(tagged)
        assert isinstance(decoded, PreToolUse)
        assert read_file_tool_call(decoded) == call

    @given(payload=mcp_payloads)
    def test_mcp_tools_have_no_file_call(self, payload: PreToolUse) -> None:
        assert read_file_tool_call(payload) is None


@given(output=outputs)
def test_response_round_trips(output: HookOutput) -> None:
    response = HookResponse(hook_specific_output=output)
    body = msgspec.json.encode(response)
    assert msgspec.json.decode(body, type=HookResponse) == response


@given(output=outputs)
def test_response_names_its_event_and_uses_camel_case(output: HookOutput) -> None:
    body = msgspec.json.encode(HookResponse(hook_specific_output=output))
    wire = msgspec.json.decode(body, type=dict[str, dict[str, str]])
    specific = wire['hookSpecificOutput']
    assert specific['hookEventName'] == type(output).__name__.removesuffix('Output')
    assert not any('_' in name for name in specific)


@given(first=permissions, second=permissions)
def test_the_strictest_permission_wins(first: PreToolUseOutput, second: PreToolUseOutput) -> None:
    merged = first.merge(second)
    assert merged.strictness == max(first.strictness, second.strictness)


@given(first=permissions, second=permissions, third=permissions)
def test_permission_merging_is_associative(
    first: PreToolUseOutput, second: PreToolUseOutput, third: PreToolUseOutput
) -> None:
    assert first.merge(second).merge(third) == first.merge(second.merge(third))


@given(first=contexts, second=contexts)
def test_merged_context_keeps_both_texts_in_order(
    first: PostToolUseOutput, second: PostToolUseOutput
) -> None:
    merged = first.merge(second).additional_context
    assert merged.startswith(first.additional_context)
    assert merged.endswith(second.additional_context)
