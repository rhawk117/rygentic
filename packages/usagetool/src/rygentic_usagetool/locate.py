"""Maps a working directory to the path of its repository's main checkout."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

WORKTREE_MARKER = '/.claude/worktrees/'


@runtime_checkable
class RepositoryLocator(Protocol):
    def locate(self, cwd: str) -> str: ...


def find_removed_worktree_owner(cwd: str) -> str | None:
    owner, _, name = cwd.partition(WORKTREE_MARKER)
    return owner if owner and name and not Path(cwd).exists() else None


def find_main_checkout(folder: Path) -> Path:
    git_entry = folder.joinpath('.git')
    if git_entry.is_dir():
        return folder

    pointer = git_entry.read_text(encoding='utf-8').removeprefix('gitdir:').strip()
    git_dir = Path(os.path.normpath(folder.joinpath(pointer)))
    holder = git_dir.parent
    if holder.name == 'worktrees' and holder.parent.name == '.git':
        return holder.parent.parent

    return folder


def find_repository(cwd: str) -> str:
    if (owner := find_removed_worktree_owner(cwd)) is not None:
        return owner

    path = Path(cwd)
    if not path.is_absolute():
        return cwd

    folders = (path, *path.parents)
    checkout = next((folder for folder in folders if folder.joinpath('.git').exists()), None)
    if checkout is None:
        return cwd

    return str(find_main_checkout(checkout))


@dataclass(slots=True, kw_only=True, frozen=True)
class GitRepositoryLocator:
    repositories: dict[str, str] = field(default_factory=dict)

    def locate(self, cwd: str) -> str:
        if cwd not in self.repositories:
            self.repositories[cwd] = find_repository(cwd)

        return self.repositories[cwd]
