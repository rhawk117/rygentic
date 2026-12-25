from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.errors import CannotCheckError
from rygentic_core.findings import error
from rygentic_skilltool.validate.skill import check_skill, validate_skill

from packages.skilltool.tests.fakes import FakeValidator

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.mark import ParameterSet
    from rygentic_core.findings import Level

    from packages.skilltool.tests.skills import SkillRoot

UNCLOSED_YAML = 'name: demo-skill\ndescription: "unclosed\n'


@dataclass(slots=True, kw_only=True, frozen=True)
class BodyProblem:
    name: str
    body: str
    message: str
    level: Level = 'error'
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def body_problem_cases() -> pytest.MarkDecorator:
    empty = BodyProblem(name='empty', body='\n', message='no Markdown body')
    too_long = BodyProblem(
        name='over-500-lines',
        body='# Demo\n' + 'line\n' * 520,
        message='SKILL.md is 525 lines',
        level='warning',
    )
    missing_file = BodyProblem(
        name='missing-file',
        body='# Demo\n\nRun scripts/missing.py first.\n',
        message='body references scripts/missing.py but it does not exist',
    )
    escaping = BodyProblem(
        name='escapes-with-dotdot',
        body='# Demo\n\nSee [notes](../notes.md).\n',
        message='reference escapes the skill directory: ../notes.md',
    )
    missing_behind_variable = BodyProblem(
        name='missing-file-behind-the-skill-variable',
        body='# Demo\n\nRun ${CLAUDE_SKILL_DIR}/scripts/missing.py first.\n',
        message='body references scripts/missing.py but it does not exist',
        marks=(pytest.mark.regression,),
    )
    problems = (empty, too_long, missing_file, missing_behind_variable, escaping)
    return pytest.mark.parametrize('problem', [problem.param for problem in problems])


@pytest.fixture
def symlinked_outside_skill(skill_root: SkillRoot) -> Path:
    skill_dir = skill_root.write(body='# Demo\n\nRun scripts/host.\n')
    skill_dir.joinpath('scripts').mkdir()
    skill_dir.joinpath('scripts', 'host').symlink_to('/etc/hostname')
    return skill_dir


@pytest.fixture
def reference_through_symlink_skill(skill_root: SkillRoot) -> Path:
    outside = skill_root.root.joinpath('outside.md')
    outside.write_text('x', encoding='utf-8')
    skill_dir = skill_root.write(body='# Demo\n\nRead references/outside.md.\n')
    skill_dir.joinpath('references').mkdir()
    skill_dir.joinpath('references', 'outside.md').symlink_to(outside)
    return skill_dir


@pytest.fixture
def empty_assets_skill(skill_root: SkillRoot) -> Path:
    skill_dir = skill_root.write()
    skill_dir.joinpath('assets').mkdir()
    return skill_dir


@pytest.fixture
def unreferenced_file_skill(skill_root: SkillRoot) -> Path:
    skill_dir = skill_root.write()
    skill_dir.joinpath('references').mkdir()
    skill_dir.joinpath('references', 'extra.md').write_text('x', encoding='utf-8')
    return skill_dir


@pytest.fixture
def referenced_files_skill(skill_root: SkillRoot) -> Path:
    skill_dir = skill_root.write(body='# Demo\n\nRead references/extra.md and scripts/.\n')
    skill_dir.joinpath('references').mkdir()
    skill_dir.joinpath('references', 'extra.md').write_text('x', encoding='utf-8')
    skill_dir.joinpath('scripts').mkdir()
    skill_dir.joinpath('scripts', 'run.py').write_text('x', encoding='utf-8')
    return skill_dir


@pytest.fixture
def variable_reference_skill(skill_root: SkillRoot) -> Path:
    skill_dir = skill_root.write(
        body='# Demo\n\nRead ${CLAUDE_SKILL_DIR}/references/extra.md first.\n'
    )
    skill_dir.joinpath('references').mkdir()
    skill_dir.joinpath('references', 'extra.md').write_text('x', encoding='utf-8')
    return skill_dir


class TestCheckSkill:
    empty_links = '# Demo\n\nSee [the notes]( ) and [more](<>).\n'

    def assert_reported(self, skill_dir: Path, level: Level, message: str) -> None:
        findings = check_skill(skill_dir)
        levels = [finding.level for finding in findings if message in finding.message]

        assert levels == [level], findings

    def test_a_clean_skill_has_no_findings(self, skill_root: SkillRoot) -> None:
        assert check_skill(skill_root.write()) == []

    def test_a_directory_without_a_skill_file_is_an_error(self, tmp_path: Path) -> None:
        self.assert_reported(tmp_path, 'error', 'SKILL.md not found')

    @body_problem_cases()
    def test_a_body_problem_is_reported(self, skill_root: SkillRoot, problem: BodyProblem) -> None:
        skill_dir = skill_root.write(body=problem.body)

        self.assert_reported(skill_dir, problem.level, problem.message)

    def test_an_empty_link_target_is_not_a_reference(self, skill_root: SkillRoot) -> None:
        assert check_skill(skill_root.write(body=self.empty_links)) == []

    def test_a_resource_symlink_that_points_outside_is_an_error(
        self, symlinked_outside_skill: Path
    ) -> None:
        message = 'scripts/host is a symlink outside the skill directory'

        self.assert_reported(symlinked_outside_skill, 'error', message)

    def test_a_reference_that_escapes_through_a_symlink_is_an_error(
        self, reference_through_symlink_skill: Path
    ) -> None:
        message = 'escapes the skill directory through a symlink'

        self.assert_reported(reference_through_symlink_skill, 'error', message)

    def test_an_empty_resource_directory_is_a_warning(self, empty_assets_skill: Path) -> None:
        self.assert_reported(empty_assets_skill, 'warning', 'assets/ is empty')

    def test_a_resource_file_nothing_refers_to_is_a_warning(
        self, unreferenced_file_skill: Path
    ) -> None:
        message = 'references/extra.md is never referenced'

        self.assert_reported(unreferenced_file_skill, 'warning', message)

    def test_resources_the_body_refers_to_have_no_findings(
        self, referenced_files_skill: Path
    ) -> None:
        assert check_skill(referenced_files_skill) == []


class TestSkillVariable:
    @pytest.mark.regression
    def test_a_resource_behind_the_skill_variable_is_referenced(
        self, variable_reference_skill: Path
    ) -> None:
        assert check_skill(variable_reference_skill) == []


class TestInvalidYaml:
    parse_error = error('YAML frontmatter failed to parse')

    async def test_yaml_only_the_own_checks_reject_cannot_be_checked(
        self, skill_root: SkillRoot
    ) -> None:
        skill_dir = skill_root.write(UNCLOSED_YAML)

        with pytest.raises(CannotCheckError, match='field checks could not run'):
            await validate_skill(skill_dir, FakeValidator())

    async def test_yaml_claude_reported_is_not_reported_twice(self, skill_root: SkillRoot) -> None:
        skill_dir = skill_root.write(UNCLOSED_YAML)
        validator = FakeValidator(findings=(self.parse_error,))

        assert await validate_skill(skill_dir, validator) == [self.parse_error]
