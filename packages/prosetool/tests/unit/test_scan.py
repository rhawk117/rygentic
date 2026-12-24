from typing import TYPE_CHECKING

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_prosetool.documents import Document
from rygentic_prosetool.scan import Cluster, Hit, ScanOptions, scan_document

if TYPE_CHECKING:
    from rygentic_prosetool.scan import DocumentReport

TELLS = (
    *('It', 'is', 'a', 'testament', 'to', 'the', 'team,', 'in', 'order', 'to', 'win.'),
    *('It', 'is', 'not', 'just', 'a', 'tool', 'but', 'a', 'habit.'),
)


def scan(text: str, threshold: int = 3) -> DocumentReport:
    options = ScanOptions(cluster_threshold=threshold)
    return scan_document(Document(source='draft.md', text=text), options)


def text_that_is_not_prose_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('See https://a.example/vibrant-crucial now.\n', id='bare-url'),
            pytest.param('[x]: https://a.example/vibrant\n', id='link-definition'),
            pytest.param('One.\n\n<!-- a vibrant\n\ncrucial note -->\n', id='html-comment'),
            pytest.param('Run:\n\n    vibrant = crucial\n', id='indented-code'),
            pytest.param('She said "a vibrant,\ncrucial town" today.\n', id='quote-on-two-lines'),
        ],
    )


class TestHits:
    gaps = st.lists(st.sampled_from((' ', '\n', '\n  ')), min_size=len(TELLS), max_size=len(TELLS))
    lines_before = st.lists(st.sampled_from(('plain text', '', '- an item', '# T')), max_size=5)
    long_word = 'x' * 200

    def test_a_hit_names_its_rule_and_place(self) -> None:
        report = scan('# T\n\nPlain.\nA vibrant town.\n')

        assert report.hits == (
            Hit(
                rule_id='P04',
                name='promotional language',
                category='content',
                line=4,
                column=3,
                paragraph=3,
                excerpt='vibrant',
            ),
        )
        assert (report.source, report.words) == ('draft.md', 6)
        assert report.hits_per_1000_words == 166.7

    @given(before=lines_before)
    def test_a_hit_on_a_later_line_keeps_its_place(self, before: list[str]) -> None:
        (hit,) = scan('\n'.join([*before, 'A vibrant town.'])).hits

        assert (hit.line, hit.column) == (len(before) + 1, 3)

    @pytest.mark.regression
    @given(gaps=gaps)
    @example(gaps=['\n'] * len(TELLS)).via('a phrase split over two lines was missed')
    def test_wrapping_a_paragraph_keeps_its_hits(self, gaps: list[str]) -> None:
        wrapped = ''.join(f'{word}{gap}' for word, gap in zip(TELLS, gaps, strict=True))

        assert scan(wrapped).rule_counts == {'P01': 1, 'P09': 1, 'P23': 1}

    def test_a_phrase_does_not_run_on_into_the_next_block(self) -> None:
        assert scan('- It went in\n- order to win\n').hits == ()

    @pytest.mark.regression
    @text_that_is_not_prose_cases()
    def test_text_that_is_not_prose_has_no_hits(self, text: str) -> None:
        assert scan(text).hits == ()

    def test_a_tracking_parameter_in_a_link_is_a_hit(self) -> None:
        report = scan('See [x](https://a.example/?utm_source=chatgpt.com).\n')

        assert report.rule_counts == {'P34': 1}

    def test_an_excerpt_is_short(self) -> None:
        report = scan(f'- **{self.long_word}:** x\n')

        assert [len(hit.excerpt) for hit in report.hits] == [80]

    def test_an_empty_document_has_no_density(self) -> None:
        report = scan('')

        assert (report.words, report.hits_per_1000_words, report.hits) == (0, 0.0, ())


class TestClusters:
    paragraphs = st.lists(
        st.sampled_from((
            'A plain line.',
            'A vibrant and crucial line.',
            'A vibrant, crucial line that serves as a gate.',
        )),
        min_size=1,
        max_size=6,
    )
    advisory_paragraph = 'A vibrant, crucial, and new town. It has parks, shops, and bars.\n'

    @given(paragraphs=paragraphs, threshold=st.integers(min_value=1, max_value=4))
    def test_a_paragraph_is_a_cluster_from_the_threshold(
        self, paragraphs: list[str], threshold: int
    ) -> None:
        report = scan('\n\n'.join(paragraphs), threshold)

        tells = ('vibrant', 'crucial', 'serves as')
        counts = [sum(tell in paragraph for tell in tells) for paragraph in paragraphs]
        expected = [index * 2 + 1 for index, count in enumerate(counts) if count >= threshold]
        assert [cluster.paragraph for cluster in report.clusters] == expected
        assert sum(report.rule_counts.values()) == len(report.hits) == sum(counts)

    def test_one_rule_that_repeats_is_not_a_cluster(self) -> None:
        assert scan('Crucial, crucial, crucial.\n').clusters == ()

    def test_a_cluster_spans_the_lines_of_its_paragraph(self) -> None:
        report = scan('A vibrant line,\na crucial line,\nand it serves as a gate.\n')

        assert report.clusters == (Cluster(paragraph=1, rule_ids=('P04', 'P07', 'P08')),)

    def test_an_advisory_hit_does_not_count_toward_a_cluster(self) -> None:
        report = scan(self.advisory_paragraph)

        assert set(report.rule_counts) == {'P04', 'P07', 'P10'}
        assert [hit.rule_id for hit in report.hits if hit.advisory] == ['P10']
        assert report.clusters == ()
