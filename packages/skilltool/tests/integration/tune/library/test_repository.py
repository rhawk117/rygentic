from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.tune.errors import (
    DuplicateSkillError,
    MissingFrontmatterError,
    RewriteMismatchError,
    StaleSkillError,
)
from rygentic_skilltool.tune.library.repository import FileSkillRepository, read_skill

from packages.skilltool.tests.samples import SKILLS

if TYPE_CHECKING:
    from pathlib import Path

    from packages.skilltool.tests.integration.tune.library_files import LibraryFiles


@pytest.fixture
def jira_file(library_files: LibraryFiles) -> Path:
    return library_files.skill_file('jira')


@pytest.fixture
def aliased_skill_file(library_files: LibraryFiles) -> Path:
    frontmatter = 'name: aliased\ndescription: &shared old\nwhen_to_use: *shared\n'
    return library_files.write_skill('aliased', frontmatter)


class TestReadSkill:
    def test_when_to_use_is_read_without_its_line_ending(self, library_files: LibraryFiles) -> None:
        frontmatter = 'name: s\ndescription: d\nwhen_to_use: |\n  use it now\n'

        assert read_skill(library_files.write_skill('s', frontmatter)).when_to_use == 'use it now'

    def test_a_missing_when_to_use_is_empty(self, jira_file: Path) -> None:
        assert read_skill(jira_file).when_to_use == ''


class TestDiscover:
    repository = FileSkillRepository()

    def test_a_directory_is_searched_for_skill_files(self, library_files: LibraryFiles) -> None:
        skills = self.repository.discover([library_files.skills_dir])

        assert tuple((skill.name, skill.description) for skill in skills) == SKILLS

    @pytest.mark.regression
    def test_a_skill_directory_is_read_as_that_skill(self, jira_file: Path) -> None:
        skills = self.repository.discover([jira_file.parent])

        assert [skill.name for skill in skills] == ['jira']

    def test_a_skill_found_twice_is_refused(
        self, library_files: LibraryFiles, jira_file: Path
    ) -> None:
        with pytest.raises(DuplicateSkillError):
            self.repository.discover([library_files.skills_dir, jira_file])


class TestPlanWrite:
    repository = FileSkillRepository()

    def test_a_committed_write_replaces_the_description(self, jira_file: Path) -> None:
        self.repository.plan_write(read_skill(jira_file), 'Use for: "sprints"').commit()

        assert read_skill(jira_file).description == 'Use for: "sprints"'

    def test_windows_line_endings_are_kept(self, jira_file: Path) -> None:
        windows_bytes = jira_file.read_bytes().replace(b'\n', b'\r\n')
        jira_file.write_bytes(windows_bytes)
        skill = read_skill(jira_file)

        self.repository.plan_write(skill, 'new').commit()

        expected = windows_bytes.replace(skill.description.encode(), b'"new"')
        assert jira_file.read_bytes() == expected

    def test_a_file_edited_since_it_was_read_is_refused(self, jira_file: Path) -> None:
        recorded = read_skill(jira_file)
        jira_file.write_text('---\nname: jira\ndescription: edited\n---\n', encoding='utf-8')

        with pytest.raises(StaleSkillError):
            self.repository.plan_write(recorded, 'new')

    def test_a_file_broken_since_it_was_read_is_refused(self, jira_file: Path) -> None:
        recorded = read_skill(jira_file)
        jira_file.write_text('---\nname: jira\n---\n', encoding='utf-8')

        with pytest.raises(MissingFrontmatterError):
            self.repository.plan_write(recorded, 'new')

    def test_a_rewrite_that_changes_another_field_is_refused(
        self, aliased_skill_file: Path
    ) -> None:
        with pytest.raises(RewriteMismatchError):
            self.repository.plan_write(read_skill(aliased_skill_file), 'new')
