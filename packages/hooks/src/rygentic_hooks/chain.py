"""Runs every handler of one hook event in order and merges what they return."""

from dataclasses import dataclass, field
from functools import reduce
from typing import TYPE_CHECKING, Protocol, Self, runtime_checkable

from rygentic_hooks.claude import (
    HookResponse,
    PostToolUseOutput,
    PreToolUseOutput,
    StopOutput,
    decode_payload,
)
from rygentic_hooks.errors import UnexpectedEventError

if TYPE_CHECKING:
    from rygentic_hooks.claude import HookEvent, HookPayload


@runtime_checkable
class HookHandler[Payload, Output](Protocol):
    async def handle(self, payload: Payload) -> Output | None: ...


@runtime_checkable
class HookRoute(Protocol):
    async def respond(self, payload: HookPayload) -> HookResponse | None: ...


def merge_outputs[Output: (PreToolUseOutput, PostToolUseOutput, StopOutput)](
    earlier: Output, later: Output
) -> Output:
    return earlier.merge(later)


@dataclass(slots=True, kw_only=True, frozen=True)
class HookChain[Payload, Output: (PreToolUseOutput, PostToolUseOutput, StopOutput)]:
    payload_type: type[Payload]
    handlers: tuple[HookHandler[Payload, Output], ...]

    async def respond(self, payload: HookPayload) -> HookResponse | None:
        if not isinstance(payload, self.payload_type):
            raise UnexpectedEventError(
                expected=self.payload_type.__name__, received=type(payload).__name__
            )

        results = [await handler.handle(payload) for handler in self.handlers]
        outputs = [result for result in results if result is not None]
        if not outputs:
            return None

        return HookResponse(hook_specific_output=reduce(merge_outputs, outputs))


type HookRoutes = dict[HookEvent, HookRoute]


@dataclass(slots=True, kw_only=True, frozen=True)
class HookRouter:
    routes: HookRoutes = field(default_factory=dict)

    def mount(self, routes: HookRoutes) -> Self:
        self.routes.update(routes)
        return self

    async def dispatch(self, event: HookEvent, body: bytes) -> HookResponse | None:
        return await self.routes[event].respond(decode_payload(body))
