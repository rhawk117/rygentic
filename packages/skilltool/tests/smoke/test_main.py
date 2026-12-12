import shutil
from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.main import main

from packages.skilltool.tests.skills import DESCRIPTION, SkillRoot

if TYPE_CHECKING:
    from pathlib import Path


def collection_name_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'collection',
        [
            pytest.param('skills', id='skills-directory'),
            pytest.param('collection', id='other-directory'),
            pytest.param('my skills', id='space-in-path', marks=pytest.mark.regression),
        ],
    )


@pytest.fixture
def claude_on_path() -> None:
    if shutil.which('claude') is None:
        pytest.skip('Claude Code is not installed')


@pytest.mark.usefixtures('claude_on_path')
class TestValidateWithClaude:
    name_mapping = f'name: {{a: b}}\ndescription: {DESCRIPTION}\n'
    no_description = 'name: sibling-skill\n'

    @collection_name_cases()
    def test_claude_reports_only_the_named_skill(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], collection: str
    ) -> None:
        skills = SkillRoot(root=tmp_path.joinpath(collection))
        skills.write(self.no_description, directory='sibling-skill')

        assert main(['validate', str(skills.write(self.name_mapping))]) == 1

        output = capsys.readouterr().out
        assert 'name must be a string' in output
        assert 'No description in frontmatter' not in output
