import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_core.frontmatter import parse_markdown, split_frontmatter

LINE_ENDS = st.sampled_from(('\n', '\r\n'))
YAML_LINES = st.text(alphabet='ab: -', max_size=12).filter(lambda line: line.rstrip() != '---')


@st.composite
def fenced_documents(draw: st.DrawFn) -> str:
    end = draw(LINE_ENDS)
    yaml = draw(st.lists(YAML_LINES, max_size=4))
    body = draw(st.text(max_size=30))
    return end.join(['---', *yaml, '---', body])


def unfenced_text_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('', id='empty'),
            pytest.param('# Title\n', id='no-fence'),
            pytest.param('---\nname: a\n', id='unclosed'),
            pytest.param('\n---\nname: a\n---\n', id='fence-below-the-first-line'),
        ],
    )


class TestSplitFrontmatter:
    @given(text=fenced_documents())
    def test_rendering_gives_back_the_exact_text(self, text: str) -> None:
        block = split_frontmatter(text)

        assert block is not None
        assert block.render() == text

    @unfenced_text_cases()
    def test_text_without_a_closed_leading_fence_has_no_frontmatter(self, text: str) -> None:
        assert split_frontmatter(text) is None

    def test_an_indented_separator_inside_a_value_does_not_close_the_fence(self) -> None:
        block = split_frontmatter('---\nname: |\n  ---\n  kept\n---\nbody\n')

        assert block is not None
        assert block.frontmatter == 'name: |\n  ---\n  kept\n'
        assert block.body == 'body\n'


class TestParseMarkdown:
    def test_fields_and_body_are_separated(self) -> None:
        parsed = parse_markdown('---\nname: demo\n---\n# Demo\n')

        assert parsed.fields == {'name': 'demo'}
        assert parsed.body == '# Demo\n'

    def test_an_empty_frontmatter_has_no_fields(self) -> None:
        assert parse_markdown('---\n---\nbody').fields == {}

    def test_a_frontmatter_that_is_not_a_mapping_is_not_fields(self) -> None:
        assert parse_markdown('---\n- a\n---\nbody').fields is None

    def test_invalid_yaml_is_reported_on_one_line(self) -> None:
        parsed = parse_markdown('---\nname: [open\n---\nbody')

        assert parsed.fields is None
        assert parsed.yaml_problem is not None
        assert '\n' not in parsed.yaml_problem

    def test_a_key_that_is_not_a_string_is_reported_and_left_out(self) -> None:
        parsed = parse_markdown('---\nname: demo\n1: one\n---\nbody')

        assert parsed.fields == {'name': 'demo'}
        assert parsed.key_problem is not None
