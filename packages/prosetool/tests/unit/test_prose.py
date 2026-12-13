from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_prosetool.prose import mask_secondhand, select_prose

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

WORDS = st.text('abc ,.', min_size=1, max_size=10)


@given(text=st.text())
def test_masking_keeps_every_column(text: str) -> None:
    assert len(mask_secondhand(text)) == len(text)


def secondhand_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'span',
        [
            pytest.param('`{}`', id='code'),
            pytest.param('[x]({})', id='link-target'),
            pytest.param('"{}"', id='straight-quotes'),
            pytest.param(
                '\N{LEFT DOUBLE QUOTATION MARK}{}\N{RIGHT DOUBLE QUOTATION MARK}',
                id='curly-quotes',
            ),
        ],
    )


@secondhand_cases()
@given(before=WORDS, after=WORDS)
def test_only_the_text_inside_a_secondhand_span_is_masked(
    span: str, before: str, after: str
) -> None:
    masked = mask_secondhand(f'{before}{span.format("delve")}{after}')

    assert masked.startswith(before)
    assert masked.endswith(after)
    assert 'delve' not in masked


@dataclass(slots=True, kw_only=True, frozen=True)
class ProseSelection:
    name: str
    text: str
    places: tuple[tuple[int, int], ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def prose_selection_cases() -> pytest.MarkDecorator:
    paragraphs = ProseSelection(
        name='two-paragraphs', text='a\nb\n\n\nc\n', places=((1, 1), (2, 1), (5, 5))
    )
    frontmatter = ProseSelection(
        name='frontmatter', text='---\nname: x\n---\na\n', places=((4, 4),)
    )
    never_closed = ProseSelection(
        name='frontmatter-that-is-never-closed',
        text='---\na\n',
        places=((1, 1), (2, 1)),
        marks=(pytest.mark.regression,),
    )
    fence = ProseSelection(name='fence', text='a\n```\nb\n```\nc\n', places=((1, 1), (5, 5)))
    nested = ProseSelection(
        name='fence-inside-a-longer-fence',
        text='````\n```\nb\n```\nb\n````\nc\n',
        places=((7, 7),),
        marks=(pytest.mark.regression,),
    )
    quote = ProseSelection(name='block-quote', text='a\n> b\nc\n', places=((1, 1), (3, 3)))
    separator = ProseSelection(
        name='line-separator-in-the-frontmatter',
        text='---\nname: a\N{LINE SEPARATOR}b\n---\na\n',
        places=((4, 4),),
        marks=(pytest.mark.regression,),
    )
    byte_order_mark = ProseSelection(
        name='byte-order-mark-before-the-frontmatter',
        text='\N{ZERO WIDTH NO-BREAK SPACE}---\nname: x\n---\na\n',
        places=((4, 4),),
        marks=(pytest.mark.regression,),
    )
    cases = [
        paragraphs,
        frontmatter,
        never_closed,
        fence,
        nested,
        quote,
        separator,
        byte_order_mark,
    ]
    return pytest.mark.parametrize('selection', [case.param for case in cases])


class TestSelectProse:
    @prose_selection_cases()
    def test_lines_keep_their_number_and_paragraph(self, selection: ProseSelection) -> None:
        lines = select_prose(selection.text)

        assert tuple((line.number, line.paragraph) for line in lines) == selection.places
