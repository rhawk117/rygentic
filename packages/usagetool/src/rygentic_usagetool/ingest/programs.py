"""The only parts of a tool's input that are kept: a program, a repository file and a skill."""

import re
from os.path import normpath
from pathlib import PurePath, PurePosixPath

WORD_PART = r"""
    (?: ' [^']* '
      | " (?: [^"\\`$] | \\. | \$\{\w+\} | \$ (?! [({] ) )* "
      | \\ .
      | \$\{\w+\}
      | \$ (?! [({'"] )
      | [^\s'"\\`$;&|<>()]
    )
"""
GAP = r'(?: \s | \\\n )'
ASSIGNMENT = rf'[A-Za-z_]\w* \+? = {WORD_PART}*+ {GAP}++'
CHANGE_DIRECTORY = rf"""
    cd [ \t]++ (?! \# ) {WORD_PART}++
    [ \t]*+ (?: && | ; ) {GAP}*+ (?= \S )
    (?:{ASSIGNMENT})*+
"""
FIRST_WORD = r"""(?P<word> [^\s'"\\`$;&|<>()={}]++ ) (?= $ | [\s;&|] )"""
COMMAND_PATTERN = re.compile(
    rf'\s*+ (?:{ASSIGNMENT})*+ (?:{CHANGE_DIRECTORY})*+ {FIRST_WORD}', re.VERBOSE
)
PROGRAM_NAME = re.compile(r'(?=.*[A-Za-z])\w[\w.+-]*', re.ASCII)
SKILL_NAME = re.compile(r'[A-Za-z0-9_.-]+(?::[A-Za-z0-9_.-]+)?')
WORKTREE_FOLDER = PurePosixPath('.claude', 'worktrees')


def find_program(command: object) -> str | None:
    if not isinstance(command, str):
        return None

    matched = COMMAND_PATTERN.match(command)
    if not matched:
        return None

    name = PurePosixPath(matched['word']).name
    return name if PROGRAM_NAME.fullmatch(name) else None


def find_file_path(file_path: object, repository: PurePath) -> str | None:
    if not isinstance(file_path, str):
        return None

    path = PurePath(normpath(file_path))
    if path == repository or not path.is_relative_to(repository):
        return None

    relative_path = path.relative_to(repository)
    parts = relative_path.parts
    if relative_path.is_relative_to(WORKTREE_FOLDER):
        parts = parts[len(WORKTREE_FOLDER.parts) + 1 :]

    return '/'.join(parts) or None


def find_skill(skill: object) -> str | None:
    if not isinstance(skill, str):
        return None

    return skill if SKILL_NAME.fullmatch(skill) else None
