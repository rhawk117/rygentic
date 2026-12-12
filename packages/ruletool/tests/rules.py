"""Builds rule files and instruction files for the tests."""

import json
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_ruletool.files import InstructionFile

if TYPE_CHECKING:
    from collections.abc import Iterable

SECTIONS = ('scope', 'conventions', 'examples', 'anti_patterns', 'verification')


def write_sections(names: Iterable[str] = SECTIONS) -> str:
    return '\n'.join(f'<{name}>\nText.\n</{name}>\n' for name in names)


def scoped_to(*patterns: str) -> str:
    return f'---\npaths: {json.dumps(patterns)}\n---\n'


SOUND_RULE = f'{scoped_to("src/**/*.py")}{write_sections()}'


def instruction_file(name: str, text: str) -> InstructionFile:
    return InstructionFile(root=Path('/project'), name=name, text=text)
