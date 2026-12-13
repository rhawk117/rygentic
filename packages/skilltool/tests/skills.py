"""Writes the sample skill directories that the validation tests check."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

DESCRIPTION = 'Summarize a file. Use when the user asks for a summary of a file.'
CLEAN_FRONTMATTER = f'name: demo-skill\ndescription: {DESCRIPTION}\n'
CLEAN_BODY = '# Demo\n\nSummarize the file the user names.\n'


@dataclass(slots=True, kw_only=True, frozen=True)
class SkillRoot:
    root: Path

    def write(
        self,
        frontmatter: str = CLEAN_FRONTMATTER,
        *,
        body: str = CLEAN_BODY,
        directory: str = 'demo-skill',
    ) -> Path:
        skill_dir = self.root.joinpath(directory)
        skill_dir.mkdir(parents=True)
        text = f'---\n{frontmatter}---\n{body}'
        skill_dir.joinpath('SKILL.md').write_text(text, encoding='utf-8')
        return skill_dir
