"""Audits the instruction files of a project together."""

from dataclasses import replace
from itertools import chain
from typing import TYPE_CHECKING

from rygentic_core.errors import UnreadableFileError
from rygentic_core.files import read_text_file
from rygentic_core.findings import error, info, warning
from rygentic_core.frontmatter import parse_markdown

from rygentic_ruletool.commands import check_commands
from rygentic_ruletool.fields import check_frontmatter
from rygentic_ruletool.files import AGENTS_MD_NAMES, CLAUDE_MD_NAMES, list_imports
from rygentic_ruletool.lines import check_lines

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from rygentic_core.findings import Finding

    from rygentic_ruletool.files import InstructionFile

SKIPPED_BYTES = 4 * 1024 * 1024
TARGET_LINES = 200
MAX_IMPORT_HOPS = 4


def always_loads(entry: InstructionFile) -> bool:
    return 'paths' not in (parse_markdown(entry.text).fields or {})


def check_rule_frontmatter(entry: InstructionFile) -> list[Finding]:
    findings = [
        replace(finding, message=f'{entry.name}: {finding.message}')
        for finding in check_frontmatter(parse_markdown(entry.text))
    ]
    if not always_loads(entry):
        return findings

    launch_note = info(
        f'{entry.name}: no paths frontmatter, so this rule loads at launch in every '
        'session, like .claude/CLAUDE.md'
    )
    return [*findings, launch_note]


def check_size(entry: InstructionFile) -> list[Finding]:
    if entry.size > SKIPPED_BYTES:
        return [error(f'{entry.name}: over 4 MiB, so Claude Code skips the file entirely')]

    if entry.line_count < TARGET_LINES:
        return []

    return [
        warning(
            f'{entry.name}: {entry.line_count} lines, at or over the {TARGET_LINES}-line target; '
            'move what matters for only part of the codebase into path-scoped rules'
        )
    ]


def check_imports(entry: InstructionFile) -> list[Finding]:
    return [
        info(
            f'{entry.name}:{imported.line}: `@{imported.target}` expands at launch and does not '
            'reduce context; split for organization, not for cost'
        )
        for imported in entry.imports
    ]


def list_imported_paths(path: Path) -> list[Path]:
    try:
        text = read_text_file(path)
    except UnreadableFileError:
        return []

    return [path.parent.joinpath(found.target).resolve() for found in list_imports(text)]


def list_loaded_paths(entry: InstructionFile) -> set[Path]:
    loaded: set[Path] = {entry.path.resolve()}
    latest: set[Path] = {entry.path}
    for _ in range(MAX_IMPORT_HOPS):
        latest = set(chain.from_iterable(map(list_imported_paths, latest))) - loaded
        loaded.update(latest)

    return loaded


def find_unread_agents_files(files: Sequence[InstructionFile]) -> list[InstructionFile]:
    claude_files = [entry for entry in files if entry.name in CLAUDE_MD_NAMES]
    if not claude_files:
        return []

    loaded = set(chain.from_iterable(map(list_loaded_paths, claude_files)))
    return [
        entry
        for entry in files
        if entry.name in AGENTS_MD_NAMES and entry.path.resolve() not in loaded
    ]


def report_unread(entry: InstructionFile) -> Finding:
    return warning(
        f'{entry.name}: a CLAUDE.md exists but does not import this file, so Claude Code '
        'reads only the CLAUDE.md files by default; import it with @ or symlink them'
    )


def audit_files(files: Sequence[InstructionFile]) -> list[Finding]:
    unread = find_unread_agents_files(files)
    rules = [entry for entry in files if entry.is_rule]
    named = [entry for entry in files if not entry.is_rule and entry not in unread]
    always_on = [*named, *filter(always_loads, rules)]
    return [
        *chain.from_iterable(map(check_rule_frontmatter, rules)),
        *chain.from_iterable(map(check_size, always_on)),
        *chain.from_iterable(map(check_lines, files)),
        *check_commands(always_on),
        *chain.from_iterable(map(check_imports, named)),
        *map(report_unread, unread),
    ]
