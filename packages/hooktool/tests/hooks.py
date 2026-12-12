"""Builds hooks files for the tests."""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_core.files import write_files

if TYPE_CHECKING:
    from pathlib import Path

type Entry = dict[str, object]

SCRIPT_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/check.py"'


def command_handler(command: str = SCRIPT_COMMAND, **extra: object) -> Entry:
    return {'type': 'command', 'command': command, 'timeout': 10, **extra}


def hooks_on(event: str, *handlers: object, **group: object) -> Entry:
    return {event: [{**group, 'hooks': list(handlers)}]}


def on_bash(*handlers: object) -> Entry:
    return hooks_on('PreToolUse', *handlers, matcher='Bash')


@dataclass(slots=True, kw_only=True, frozen=True)
class HookRoot:
    root: Path

    def write_plugin(self, hooks: object, **top_level: object) -> Path:
        text = json.dumps({'hooks': hooks, **top_level})
        write_files(self.root, {'hooks/hooks.json': text, 'hooks/scripts/check.py': ''})
        return self.root.joinpath('hooks', 'hooks.json')

    def write_settings(self, hooks: object, **top_level: object) -> Path:
        text = json.dumps({**top_level, 'hooks': hooks})
        write_files(self.root, {'.claude/settings.json': text})
        return self.root.joinpath('.claude', 'settings.json')
