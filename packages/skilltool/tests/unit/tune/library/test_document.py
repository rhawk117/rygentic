from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.errors import MissingFrontmatterError
from rygentic_skilltool.tune.library.document import parse_skill_document

if TYPE_CHECKING:
    from rygentic_skilltool.tune.library.document import SkillDocument

SKILL_MD = Path('s/SKILL.md')
BODY = '# Title\n\nBody keeps its --- separators.\n'


def description_style_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'description_yaml',
        [
            pytest.param('plain text', id='plain'),
            pytest.param('"quoted: yes"', id='quoted'),
            pytest.param('>-\n  folded one\n  folded two', id='folded'),
            pytest.param('|\n  literal one\n  literal two', id='literal'),
        ],
    )


def unusable_text_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('---\nname: s\nlicense: MIT\n---\n', id='no-description'),
            pytest.param('---\n- name\n- description\n---\n', id='not-a-mapping'),
        ],
    )


class TestWithDescription:
    printable_text = st.text(alphabet=st.characters(exclude_categories=('C', 'Zl', 'Zp')))

    def parse(self, description_yaml: str) -> SkillDocument:
        frontmatter = f'name: s\ndescription: {description_yaml}\nlicense: MIT\n'
        return parse_skill_document(SKILL_MD, f'---\n{frontmatter}---\n{BODY}')

    @description_style_cases()
    @given(description=printable_text)
    def test_only_the_description_changes(self, description_yaml: str, description: str) -> None:
        document = self.parse(description_yaml)

        rewritten = document.with_description(description)

        assert rewritten.read_fields() == {**document.read_fields(), 'description': description}
        assert rewritten.render().endswith(f'\nlicense: MIT\n---\n{BODY}')

    def test_windows_line_endings_are_kept(self) -> None:
        text = '---\r\nname: s\r\ndescription: old\r\n---\r\nbody\r\n'

        rewritten = parse_skill_document(SKILL_MD, text).with_description('new')

        assert rewritten.render() == text.replace('old', '"new"')

    @unusable_text_cases()
    def test_frontmatter_without_a_description_is_refused(self, text: str) -> None:
        document = parse_skill_document(SKILL_MD, text)

        with pytest.raises(MissingFrontmatterError):
            document.with_description('new')


def test_a_document_without_frontmatter_is_refused() -> None:
    with pytest.raises(MissingFrontmatterError):
        parse_skill_document(SKILL_MD, '# no frontmatter\n')
