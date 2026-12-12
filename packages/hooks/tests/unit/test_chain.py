from dataclasses import dataclass, field

import pytest
from rygentic_hooks.chain import HookChain
from rygentic_hooks.claude import HookResponse, PreToolUse, Stop, StopOutput
from rygentic_hooks.errors import UnexpectedEventError

type Calls = list[str]


@dataclass(slots=True, kw_only=True, frozen=True)
class RecordingHandler:
    name: str
    calls: Calls
    output: StopOutput | None = None

    async def handle(self, payload: Stop) -> StopOutput | None:
        self.calls.append(f'{self.name}:{payload.stop_hook_active}')
        return self.output


@dataclass(slots=True, kw_only=True, frozen=True)
class ChainHarness:
    calls: Calls = field(default_factory=list)

    def create_handler(self, name: str, text: str | None) -> RecordingHandler:
        output = None if text is None else StopOutput(additional_context=text)
        return RecordingHandler(name=name, calls=self.calls, output=output)

    async def respond(self, **texts: str | None) -> HookResponse | None:
        handlers = tuple(self.create_handler(name, text) for name, text in texts.items())
        chain = HookChain(payload_type=Stop, handlers=handlers)
        return await chain.respond(Stop(stop_hook_active=True))


@pytest.fixture
def harness() -> ChainHarness:
    return ChainHarness()


class TestHookChain:
    async def test_every_handler_runs_in_order(self, harness: ChainHarness) -> None:
        await harness.respond(a='first', b=None, c='third')
        assert harness.calls == ['a:True', 'b:True', 'c:True']

    async def test_outputs_merge_into_one_response(self, harness: ChainHarness) -> None:
        response = await harness.respond(a='first', b=None, c='third')
        output = StopOutput(additional_context='first\n\nthird')
        assert response == HookResponse(hook_specific_output=output)

    async def test_silent_handlers_produce_no_response(self, harness: ChainHarness) -> None:
        assert await harness.respond(a=None, b=None) is None

    async def test_a_payload_for_another_event_is_rejected(self) -> None:
        chain = HookChain[Stop, StopOutput](payload_type=Stop, handlers=())
        with pytest.raises(UnexpectedEventError) as caught:
            await chain.respond(PreToolUse(tool_name='Bash', tool_input={}))
        assert (caught.value.expected, caught.value.received) == ('Stop', 'PreToolUse')
