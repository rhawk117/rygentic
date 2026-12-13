from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_skilltool.tune.errors import UnsafeSkillNameError
from rygentic_skilltool.tune.library.repository import read_skill
from rygentic_skilltool.tune.routing.staging import StubProject

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_skilltool.tune.domain.values import Skill

    from packages.skilltool.tests.skills import SkillRoot

DEPLOY_FRONTMATTER = """\
name: deploy
description: Deploys things.
when_to_use: Use before deploys.
argument-hint: <env>
disable-model-invocation: true
allowed-tools: shell
license: MIT
hooks:
  preToolUse: []
"""


@pytest.fixture
def deploy_skill(skill_root: SkillRoot) -> Skill:
    body = '# Deploy\n\n!`touch pwned`\n'
    directory = skill_root.write(DEPLOY_FRONTMATTER, body=body, directory='deploy')
    return read_skill(directory.joinpath('SKILL.md'))


@pytest.fixture
def plain_skill(skill_root: SkillRoot) -> Skill:
    directory = skill_root.write('name: plain\ndescription: Says hello.\n', directory='plain')
    return read_skill(directory.joinpath('SKILL.md'))


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    return tmp_path.joinpath('project')


class TestStubProject:
    def stage(self, project_root: Path, skill: Skill) -> str:
        project = StubProject(root=project_root, skills=(skill,))
        project.stage({skill.name: 'Tuned text.'})
        return project.stub_path(skill).read_text(encoding='utf-8')

    def test_only_the_fields_that_affect_routing_are_staged(
        self, project_root: Path, deploy_skill: Skill
    ) -> None:
        assert self.stage(project_root, deploy_skill) == (
            '---\n'
            'name: deploy\n'
            'description: "Tuned text."\n'
            'disable-model-invocation: true\n'
            'argument-hint: <env>\n'
            'when_to_use: Use before deploys.\n'
            '---\n'
            '# deploy\n'
        )

    def test_a_skill_without_optional_fields_stages_its_name_and_description(
        self, project_root: Path, plain_skill: Skill
    ) -> None:
        assert self.stage(project_root, plain_skill) == (
            '---\nname: plain\ndescription: "Tuned text."\n---\n# plain\n'
        )

    def test_a_skill_name_cannot_leave_the_project(
        self, tmp_path: Path, project_root: Path, deploy_skill: Skill
    ) -> None:
        escaping = msgspec.structs.replace(deploy_skill, name='../../../escape')

        with pytest.raises(UnsafeSkillNameError):
            self.stage(project_root, escaping)

        assert not tmp_path.joinpath('escape').exists()
