"""Finds the instruction files of a project."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_core.fences import unfenced_lines
from rygentic_core.files import read_text_file

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

CLAUDE_MD_NAMES = ('CLAUDE.md', '.claude/CLAUDE.md', 'CLAUDE.local.md')
AGENTS_MD_NAMES = ('AGENTS.md', '.claude/AGENTS.md')
RULES_GLOB = '.claude/rules/**/*.md'
CODE_SPAN = re.compile(r'`[^`\n]*`')
IMPORT_TOKEN = re.compile(r'(?<!\w)@((?:[\w./~-]|\\ )*\w)')


@dataclass(slots=True, kw_only=True, frozen=True)
class Import:
    line: int
    target: str


@dataclass(slots=True, kw_only=True, frozen=True)
class InstructionFile:
    root: Path
    name: str
    text: str

    @property
    def path(self) -> Path:
        return self.root.joinpath(self.name)

    @property
    def is_rule(self) -> bool:
        return self.name not in {*CLAUDE_MD_NAMES, *AGENTS_MD_NAMES}

    @property
    def line_count(self) -> int:
        return len(self.text.splitlines())

    @property
    def size(self) -> int:
        return len(self.text.encode())

    @property
    def imports(self) -> Iterator[Import]:
        return list_imports(self.text)


def list_imports(text: str) -> Iterator[Import]:
    return (
        Import(line=number, target=target.replace('\\ ', ' '))
        for number, line in unfenced_lines(text)
        for target in IMPORT_TOKEN.findall(CODE_SPAN.sub('', line))
    )


def count_parts(path: Path) -> int:
    return len(path.parts)


def find_rule_paths(root: Path) -> list[Path]:
    paths = sorted(root.glob(RULES_GLOB, recurse_symlinks=True), key=count_parts, reverse=True)
    return list({path.resolve(): path for path in paths}.values())


def find_instruction_files(root: Path) -> list[InstructionFile]:
    named = map(root.joinpath, (*CLAUDE_MD_NAMES, *AGENTS_MD_NAMES))
    return [
        InstructionFile(
            root=root, name=path.relative_to(root).as_posix(), text=read_text_file(path)
        )
        for path in sorted({*named, *find_rule_paths(root)})
        if path.is_file()
    ]
