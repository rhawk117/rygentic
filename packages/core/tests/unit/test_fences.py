from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_core.fences import unfenced_lines

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

MARKERS = st.builds(str.__mul__, st.sampled_from('`~'), st.integers(min_value=3, max_value=6))
CODE_LINES = st.lists(st.text(alphabet='ab <>/', max_size=8), max_size=5)


@dataclass(slots=True, kw_only=True, frozen=True)
class FencedText:
    name: str
    text: str
    kept: list[str]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def fenced_text_cases() -> pytest.MarkDecorator:
    mixed = FencedText(
        name='tildes-around-backticks',
        text='a\n~~~\n```\nb\n~~~\nc',
        kept=['a', 'c'],
    )
    nested = FencedText(
        name='longer-fence-around-a-shorter-one',
        text='a\n````md\n```\nb\n```\nd\n````\nc',
        kept=['a', 'c'],
    )
    indented = FencedText(
        name='inside-a-list',
        text='- a\n  ```py\n  b\n  ```\nc',
        kept=['- a', 'c'],
    )
    never_closed = FencedText(name='never-closed', text='a\n```\nb', kept=['a'])
    inline = FencedText(
        name='inline-code-of-three-ticks',
        text='```a``` b\nc',
        kept=['```a``` b', 'c'],
    )
    after_bullet = FencedText(
        name='opened-after-a-bullet',
        text='a\n- ```\n  b\n  ```\nc',
        kept=['a', 'c'],
        marks=(pytest.mark.regression,),
    )
    after_number = FencedText(
        name='opened-after-a-number',
        text='a\n1. ~~~\n   b\n   ~~~\nc',
        kept=['a', 'c'],
        marks=(pytest.mark.regression,),
    )
    cases = [mixed, nested, indented, never_closed, inline, after_bullet, after_number]
    return pytest.mark.parametrize('fenced', [case.param for case in cases])


class TestUnfencedLines:
    @pytest.mark.regression
    @given(text=st.text(alphabet='a\n\r\f\x85\N{LINE SEPARATOR}', min_size=1))
    @example(text='a\fb\nc').via('a form feed counted as the end of a line')
    def test_only_line_breaks_of_an_editor_start_a_line(self, text: str) -> None:
        breaks = text.replace('\r\n', '\n').replace('\r', '\n')

        assert [line for _, line in unfenced_lines(text)] == breaks.removesuffix('\n').split('\n')

    @fenced_text_cases()
    def test_only_the_lines_outside_a_fence_are_kept(self, fenced: FencedText) -> None:
        assert [line for _, line in unfenced_lines(fenced.text)] == fenced.kept

    @given(marker=MARKERS, code=CODE_LINES)
    def test_the_lines_around_a_fence_keep_their_numbers(
        self, marker: str, code: list[str]
    ) -> None:
        text = '\n'.join(['before', marker, *code, marker, 'after'])

        assert list(unfenced_lines(text)) == [(1, 'before'), (len(code) + 4, 'after')]
