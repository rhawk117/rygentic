import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.locate import GitRepositoryLocator, RepositoryLocator

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(slots=True, kw_only=True, frozen=True)
class Checkouts:
    root: Path

    def add_repository(self, name: str) -> Path:
        repository = self.root.joinpath(name)
        repository.joinpath('.git').mkdir(parents=True)
        return repository

    def add_pointer(self, folder: Path, git_dir: str) -> Path:
        folder.mkdir(parents=True)
        folder.joinpath('.git').write_text(f'gitdir: {git_dir}\n', encoding='utf-8')
        return folder


@pytest.fixture
def checkouts(tmp_path: Path) -> Checkouts:
    return Checkouts(root=tmp_path)


@pytest.fixture
def locator() -> GitRepositoryLocator:
    return GitRepositoryLocator()


class TestLocate:
    def test_it_is_a_repository_locator(self, locator: GitRepositoryLocator) -> None:
        assert isinstance(locator, RepositoryLocator)

    def test_a_subdirectory_belongs_to_the_folder_with_the_git_folder(
        self, checkouts: Checkouts, locator: GitRepositoryLocator
    ) -> None:
        repository = checkouts.add_repository('app')
        nested = repository.joinpath('src', 'deep')
        nested.mkdir(parents=True)

        assert locator.locate(str(nested)) == str(repository)

    @pytest.mark.parametrize('relative', [False, True], ids=['absolute', 'relative'])
    def test_a_linked_worktree_belongs_to_the_main_checkout(
        self, checkouts: Checkouts, locator: GitRepositoryLocator, relative: bool
    ) -> None:
        repository = checkouts.add_repository('app')
        git_dir = str(repository.joinpath('.git', 'worktrees', 'side'))
        if relative:
            git_dir = '../app/.git/worktrees/side'
        worktree = checkouts.add_pointer(checkouts.root.joinpath('side'), git_dir)

        assert locator.locate(str(worktree)) == str(repository)

    def test_a_submodule_is_its_own_repository(
        self, checkouts: Checkouts, locator: GitRepositoryLocator
    ) -> None:
        repository = checkouts.add_repository('app')
        submodule = checkouts.add_pointer(repository.joinpath('lib'), '../.git/modules/lib')

        assert locator.locate(str(submodule)) == str(submodule)

    def test_a_removed_claude_worktree_belongs_to_the_folder_before_it(
        self, checkouts: Checkouts, locator: GitRepositoryLocator
    ) -> None:
        repository = checkouts.add_repository('app')
        removed = repository.joinpath('.claude', 'worktrees', 'agent-1', 'src')

        assert locator.locate(str(removed)) == str(repository)

    def test_a_folder_with_no_repository_above_it_is_unchanged(
        self, checkouts: Checkouts, locator: GitRepositoryLocator
    ) -> None:
        folder = f'{checkouts.root}/loose/'

        assert locator.locate(folder) == folder

    def test_a_path_is_resolved_once(
        self, checkouts: Checkouts, locator: GitRepositoryLocator
    ) -> None:
        repository = checkouts.add_repository('app')
        nested = repository.joinpath('src')
        nested.mkdir()
        first = locator.locate(str(nested))

        shutil.rmtree(repository)

        assert locator.locate(str(nested)) == first
