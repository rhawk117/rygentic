"""Finds commands that compete for the same job in the files that always load."""

import re
from dataclasses import dataclass
from operator import attrgetter
from typing import TYPE_CHECKING

from rygentic_core.fences import unfenced_lines
from rygentic_core.findings import warning

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

    from rygentic_core.findings import Finding

    from rygentic_ruletool.files import InstructionFile

COMMAND_VERBS = ('test', 'build', 'lint', 'install', 'typecheck', 'format', 'dev', 'start')
BACKTICK_COMMAND = re.compile(r'`([a-z][a-z0-9_.-]*(?:\s+[^`]{0,60})?)`')


@dataclass(slots=True, kw_only=True, frozen=True)
class WrittenCommand:
    file: str
    line: int
    text: str

    def does(self, verb: str) -> bool:
        return re.search(rf'\b{verb}\b', self.text) is not None


def list_commands(entry: InstructionFile) -> Iterator[WrittenCommand]:
    return (
        WrittenCommand(file=entry.name, line=number, text=' '.join(text.split()))
        for number, line in unfenced_lines(entry.text)
        for text in BACKTICK_COMMAND.findall(line)
    )


def find_conflict(verb: str, commands: Sequence[WrittenCommand]) -> Finding | None:
    competing = [command for command in commands if command.does(verb)]
    variants = sorted({command.text for command in competing})
    if len(variants) <= 1:
        return None

    first = min(competing, key=attrgetter('file', 'line'))
    rendered = ', '.join(f'`{text}`' for text in variants)
    return warning(
        f'{first.file}:{first.line}: multiple {verb} commands across always-on files: '
        f'{rendered}; pick one or scope each'
    )


def check_commands(always_on: Iterable[InstructionFile]) -> list[Finding]:
    commands = [command for entry in always_on for command in list_commands(entry)]
    conflicts = (find_conflict(verb, commands) for verb in COMMAND_VERBS)
    return [conflict for conflict in conflicts if conflict is not None]
