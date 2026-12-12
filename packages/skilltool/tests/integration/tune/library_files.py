"""Writes the sample skills and their trigger set to disk."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec

from packages.skilltool.tests.samples import SKILLS, TRIGGERS

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(slots=True, kw_only=True, frozen=True)
class LibraryFiles:
    root: Path

    @property
    def skills_dir(self) -> Path:
        return self.root.joinpath('skills')

    @property
    def triggers_file(self) -> Path:
        return self.root.joinpath('triggers.yaml')

    def skill_file(self, directory: str) -> Path:
        return self.skills_dir.joinpath(directory, 'SKILL.md')

    def write_skill(self, directory: str, frontmatter: str) -> Path:
        path = self.skill_file(directory)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(f'---\n{frontmatter}---\n# {directory}\n'.encode())
        return path


def write_sample_library(root: Path) -> LibraryFiles:
    library = LibraryFiles(root=root)
    for name, description in SKILLS:
        library.write_skill(name, f'name: {name}\ndescription: {description}\n')

    library.triggers_file.write_bytes(msgspec.yaml.encode(TRIGGERS))
    return library
