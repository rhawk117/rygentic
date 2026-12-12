from pathlib import Path
from typing import get_args

import msgspec
import pytest
from rygentic_hooks.claude import HookEvent
from rygentic_hooks.main import create_hook_router


class CommandHook(msgspec.Struct, frozen=True, kw_only=True):
    command: str
    args: tuple[str, ...]


class HookGroup(msgspec.Struct, frozen=True, kw_only=True):
    hooks: tuple[CommandHook, ...]


class Settings(msgspec.Struct, frozen=True, kw_only=True):
    hooks: dict[str, tuple[HookGroup, ...]]


@pytest.fixture
def settings(repository_root: Path) -> Settings:
    body = repository_root.joinpath('.claude', 'settings.json').read_bytes()
    return msgspec.json.decode(body, type=Settings)


class TestSettings:
    def test_every_event_has_a_route(self) -> None:
        assert set(create_hook_router(Path()).routes) == set(get_args(HookEvent.__value__))

    def test_every_route_is_wired_once(self, settings: Settings) -> None:
        commands = {
            event: [hook.args[-2:] for group in groups for hook in group.hooks]
            for event, groups in settings.hooks.items()
        }
        routes = create_hook_router(Path()).routes
        assert commands == {event: [('rygentic-hooks', event)] for event in routes}
