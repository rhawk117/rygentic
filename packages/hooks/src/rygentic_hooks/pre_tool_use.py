"""Asks before a Write or Edit adds a lint or type suppression to a Python file."""

import asyncio
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_hooks.claude import Edit, PreToolUseOutput, Write, read_file_tool_call
from rygentic_hooks.toolchain import PythonSources

if TYPE_CHECKING:
    from collections.abc import Iterator

    from rygentic_hooks.claude import PreToolUse

type ChangeCall = Write | Edit


@dataclass(slots=True, kw_only=True, frozen=True)
class SuppressionOptions:
    pattern: str = r'(?i)#\s*(?:ruff:\s*)?noqa\b|#\s*(?:type|ty):\s*ignore\b'

    def is_suppressed(self, line: str) -> bool:
        return bool(re.search(self.pattern, line))


@dataclass(slots=True, kw_only=True, frozen=True)
class TextChange:
    before: str
    after: str


@dataclass(slots=True, kw_only=True, frozen=True)
class SuppressionPolicy:
    change: TextChange
    options: SuppressionOptions = field(default_factory=SuppressionOptions)

    def select_suppressed_lines(self, text: str) -> Iterator[str]:
        lines = map(str.strip, text.splitlines())
        return filter(self.options.is_suppressed, lines)

    @property
    def added_suppressions(self) -> tuple[str, ...]:
        before = Counter(self.select_suppressed_lines(self.change.before))
        after = Counter(self.select_suppressed_lines(self.change.after))
        return tuple((after - before).elements())


def describe_change(call: ChangeCall) -> TextChange:
    if isinstance(call, Edit):
        return TextChange(before=call.tool_input.old_string, after=call.tool_input.new_string)

    path = Path(call.tool_input.file_path)
    before = path.read_text(encoding='utf-8', errors='replace') if path.is_file() else ''
    return TextChange(before=before, after=call.tool_input.content)


@dataclass(slots=True, kw_only=True, frozen=True)
class SuppressionHandler:
    sources: PythonSources = field(default_factory=PythonSources)
    options: SuppressionOptions = field(default_factory=SuppressionOptions)

    async def handle(self, payload: PreToolUse) -> PreToolUseOutput | None:
        call = read_file_tool_call(payload)
        if not isinstance(call, Write | Edit):
            return None

        if not self.sources.includes(Path(call.tool_input.file_path)):
            return None

        change = await asyncio.to_thread(describe_change, call)
        policy = SuppressionPolicy(change=change, options=self.options)
        if not (added := policy.added_suppressions):
            return None

        listed = '\n'.join(added)
        return PreToolUseOutput(
            permission_decision='ask',
            permission_decision_reason=f'This change adds lint or type suppressions:\n{listed}',
        )
