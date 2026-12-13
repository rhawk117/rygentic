"""What Claude Code does on each hook event."""

from dataclasses import dataclass, field
from typing import Literal, get_args

type EventName = Literal[
    'SessionStart',
    'Setup',
    'UserPromptSubmit',
    'UserPromptExpansion',
    'PreSkillShellCommand',
    'PreToolUse',
    'PermissionRequest',
    'PermissionDenied',
    'PostToolUse',
    'PostToolUseFailure',
    'PostToolBatch',
    'Notification',
    'MessageDisplay',
    'SubagentStart',
    'SubagentStop',
    'TaskCreated',
    'TaskCompleted',
    'Stop',
    'StopFailure',
    'Interrupt',
    'TeammateIdle',
    'InstructionsLoaded',
    'ConfigChange',
    'CwdChanged',
    'DirectoryAdded',
    'FileChanged',
    'WorktreeCreate',
    'WorktreeRemove',
    'PreCompact',
    'PostCompact',
    'PreModelSwitch',
    'PostModelSwitch',
    'Elicitation',
    'ElicitationResult',
    'SessionEnd',
]

EVENT_NAMES = frozenset(get_args(EventName.__value__))
MATCHERLESS_EVENTS = frozenset({
    'UserPromptSubmit',
    'PostToolBatch',
    'Stop',
    'TeammateIdle',
    'TaskCreated',
    'TaskCompleted',
    'WorktreeCreate',
    'WorktreeRemove',
    'MessageDisplay',
    'CwdChanged',
})
EVERY_TOOL_CALL_EVENTS = frozenset({'PreToolUse', 'PostToolUse'})
ENFORCEMENT_EVENTS = frozenset({'PreToolUse', 'PermissionRequest', 'PreSkillShellCommand'})
FOREGROUND_EVENTS = frozenset({'Interrupt'})
PLAIN_TEXT_EVENTS = frozenset({
    'UserPromptSubmit',
    'UserPromptExpansion',
    'SessionStart',
    'PostModelSwitch',
    'PreCompact',
    'WorktreeCreate',
})
EXIT_2_IGNORED_EVENTS = frozenset({
    'PermissionRequest',
    'PermissionDenied',
    'Notification',
    'StopFailure',
    'Interrupt',
    'Setup',
    'InstructionsLoaded',
    'MessageDisplay',
})


def lowered_timeouts() -> dict[str, float]:
    return {
        'UserPromptSubmit': 30,
        'Interrupt': 30,
        'PreModelSwitch': 30,
        'PostModelSwitch': 30,
        'MessageDisplay': 10,
        'SessionEnd': 1.5,
    }


@dataclass(slots=True, kw_only=True, frozen=True)
class TimeoutDefaults:
    usual: float = 600
    lowered: dict[str, float] = field(default_factory=lowered_timeouts)

    def seconds_for(self, event: str) -> float:
        return self.lowered.get(event, self.usual)
