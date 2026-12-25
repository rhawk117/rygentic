"""Fills the current folder with the made-up archive and files of one eval case."""

import argparse
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from archive import Workspace
from projects_case import build_all_projects
from repository_cases import (
    build_denied_edits,
    build_last_session_loop,
    build_rule_check,
    build_three_sessions,
    build_two_weeks,
)
from transcript import write_session

if TYPE_CHECKING:
    from collections.abc import Callable

    from archive import Archive

type ArchiveBuilder = Callable[[Workspace], Archive]

BUILDERS: frozendict[str, ArchiveBuilder] = frozendict({
    'denied-edits': build_denied_edits,
    'did-the-rule-help': build_rule_check,
    'last-session-loop': build_last_session_loop,
    'repo-with-three-sessions': build_three_sessions,
    'time-lost-everywhere': build_all_projects,
    'two-weeks-in-this-repo': build_two_weeks,
})


def write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(BUILDERS))
    case = parser.parse_args().case
    folder = Path.cwd()
    archive = BUILDERS[case](Workspace(folder=str(folder), now=datetime.now(UTC)))
    for session in archive.sessions:
        write_session(folder.joinpath('claude-config'), session)

    for name, content in archive.files.items():
        write_file(folder.joinpath(name), content)

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
