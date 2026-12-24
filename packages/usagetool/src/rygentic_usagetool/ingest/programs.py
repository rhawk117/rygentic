"""What is kept of the strings a transcript gives: bounded names, paths, programs and skills."""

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
CONTROL_CHARACTER = re.compile(r'[\x00-\x1f\x7f-\x9f\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]')
PATH_SEPARATOR = re.compile(r'[/\\]')
KEPT_LIMIT = 256
NAME_LIMIT = 64
PART_LIMIT = 255
PATH_LIMIT = 1024


def keep_name(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > KEPT_LIMIT:
        return None

    return None if CONTROL_CHARACTER.search(value) else value


def keep_title(value: str | None) -> str | None:
    if value is None:
        return None

    return CONTROL_CHARACTER.sub(' ', value[:KEPT_LIMIT])


def keep_path(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > PATH_LIMIT:
        return None

    if CONTROL_CHARACTER.search(value):
        return None

    has_long_part = any(len(part) > PART_LIMIT for part in PATH_SEPARATOR.split(value))
    return None if has_long_part else value


def find_program(command: object) -> str | None:
    if not isinstance(command, str):
        return None

    matched = COMMAND_PATTERN.match(command)
    if not matched:
        return None

    name = PurePosixPath(matched['word']).name
    if len(name) > NAME_LIMIT:
        return None

    return name if PROGRAM_NAME.fullmatch(name) else None


def find_file_path(file_path: object, repository: PurePath) -> str | None:
    kept_path = keep_path(file_path)
    if kept_path is None:
        return None

    path = PurePath(normpath(kept_path))
    if path == repository or not path.is_relative_to(repository):
        return None

    relative_path = path.relative_to(repository)
    parts = relative_path.parts
    if relative_path.is_relative_to(WORKTREE_FOLDER):
        parts = parts[len(WORKTREE_FOLDER.parts) + 1 :]

    return '/'.join(parts) or None


def find_skill(skill: object) -> str | None:
    if not isinstance(skill, str) or len(skill) > NAME_LIMIT:
        return None

    return skill if SKILL_NAME.fullmatch(skill) else None
