from hypothesis import given
from hypothesis import strategies as st
from rygentic_prosetool.passages import read_passages
from rygentic_prosetool.prose import select_prose

LINES = ('# T', 'a "b', 'c" d', '- e', '1. f', '| g |', '> h', '```', '    i', '<!-- j', '-->', '')


class TestReadPassages:
    texts = st.lists(st.sampled_from(LINES), max_size=12).map('\n'.join)

    @given(text=texts)
    def test_every_prose_line_is_in_one_block(self, text: str) -> None:
        blocks = read_passages(text)['raw']

        assert [*block.lines for block in blocks] == list(select_prose(text))

    @given(text=texts)
    def test_masking_a_block_keeps_every_line_and_column(self, text: str) -> None:
        passages = read_passages(text)
        lengths = [[len(line.text) for line in block.lines] for block in passages['raw']]

        assert [[len(line.text) for line in block.lines] for block in passages['block']] == lengths
        assert [[len(line.text) for line in block.lines] for block in passages['links']] == lengths

    @given(text=texts)
    def test_the_document_passage_numbers_every_line(self, text: str) -> None:
        (document,) = read_passages(text)['document']

        assert [line.number for line in document.lines] == list(range(1, len(document.lines) + 1))

    def test_a_list_item_and_a_heading_are_blocks_of_their_own(self) -> None:
        blocks = read_passages('# T\na\nb\n- c\n  d\n- e\n')['block']

        assert [block.text for block in blocks] == ['# T', 'a\nb', '- c\n  d', '- e']
