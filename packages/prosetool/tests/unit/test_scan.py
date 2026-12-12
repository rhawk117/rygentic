from typing import TYPE_CHECKING

from hypothesis import given
from hypothesis import strategies as st
from rygentic_prosetool.scan import Cluster, Document, Hit, ScanOptions, scan_document

if TYPE_CHECKING:
    from rygentic_prosetool.scan import DocumentReport


class TestScanDocument:
    paragraphs = st.lists(
        st.sampled_from((
            'A plain line.',
            'A vibrant and crucial line.',
            'A vibrant, crucial line that serves as a gate.',
        )),
        min_size=1,
        max_size=6,
    )
    long_word = 'x' * 200

    def scan(self, text: str, threshold: int = 3) -> DocumentReport:
        options = ScanOptions(cluster_threshold=threshold)
        return scan_document(Document(source='draft.md', text=text), options)

    def test_a_hit_names_its_rule_and_place(self) -> None:
        report = self.scan('# T\n\nPlain.\nA vibrant town.\n')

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

    @given(paragraphs=paragraphs, threshold=st.integers(min_value=1, max_value=4))
    def test_a_paragraph_is_a_cluster_from_the_threshold(
        self, paragraphs: list[str], threshold: int
    ) -> None:
        report = self.scan('\n\n'.join(paragraphs), threshold)

        tells = ('vibrant', 'crucial', 'serves as')
        counts = [sum(tell in paragraph for tell in tells) for paragraph in paragraphs]
        expected = [index * 2 + 1 for index, count in enumerate(counts) if count >= threshold]
        assert [cluster.paragraph for cluster in report.clusters] == expected
        assert sum(report.rule_counts.values()) == len(report.hits) == sum(counts)

    def test_one_rule_that_repeats_is_not_a_cluster(self) -> None:
        assert self.scan('Crucial, crucial, crucial.\n').clusters == ()

    def test_a_cluster_spans_the_lines_of_its_paragraph(self) -> None:
        report = self.scan('A vibrant line,\na crucial line,\nand it serves as a gate.\n')

        assert report.clusters == (Cluster(paragraph=1, rule_ids=('P04', 'P07', 'P08')),)

    def test_an_excerpt_is_short(self) -> None:
        report = self.scan(f'- **{self.long_word}:** x\n')

        assert [len(hit.excerpt) for hit in report.hits] == [80]

    def test_an_empty_document_has_no_density(self) -> None:
        report = self.scan('')

        assert (report.words, report.hits_per_1000_words, report.hits) == (0, 0.0, ())
