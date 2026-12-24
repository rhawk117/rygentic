from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_prosetool.compare import compare_documents
from rygentic_prosetool.documents import Document

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_prosetool.compare import Comparison

SOURCE = """\
---
title: Launch
---

The team met Ada Lopez in Oslo on 12 May. She said "ship it" and ran `make all`.
See [the plan](https://a.example/plan?utm_source=openai&page=2) for the other 1,500 rows.

> A quoted line.

```sh
make all
```
"""
FRAGMENTS = (
    *('Ada ', 'met. ', 'v1.2.3 ', '1,500', ' 7', '"', '`', 'https://a.example/', '?utm_x=1', '&'),
    *('[a](', ')', '\n', '\n\n', '- ', '# ', '> ', '```', '    ', '<!--', '-->', '---', 'I '),
)


@dataclass(slots=True, kw_only=True, frozen=True)
class Rewrite:
    name: str
    old: str
    new: str
    added: tuple[str, ...] = ()
    dropped: tuple[str, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def text(self) -> str:
        return SOURCE.replace(self.old, self.new)

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def harmless_rewrite_cases() -> pytest.MarkDecorator:
    rewrites = [
        Rewrite(name='rewrapped', old=' in Oslo on ', new='\nin Oslo\non '),
        Rewrite(name='number-without-its-comma', old='1,500', new='1500'),
        Rewrite(name='spelled-number', old='12 May', new='twelve May'),
        Rewrite(name='tracking-parameter-removed', old='utm_source=openai&', new=''),
        Rewrite(name='sentence-that-opens-with-a-new-word', old='She said', new='Then she said'),
    ]
    return pytest.mark.parametrize('rewrite', [rewrite.param for rewrite in rewrites])


def droppable_fact_cases() -> pytest.MarkDecorator:
    rewrites = [
        Rewrite(name='name', old=' in Oslo', new='', dropped=('Oslo',)),
        Rewrite(name='number', old='1,500 ', new='', dropped=('1500',)),
    ]
    return pytest.mark.parametrize('rewrite', [rewrite.param for rewrite in rewrites])


def unfaithful_rewrite_cases() -> pytest.MarkDecorator:
    rewrites = [
        Rewrite(name='invented-number', old='12 May', new='12 May 2024', added=('2024',)),
        Rewrite(name='invented-name', old='in Oslo', new='in Oslo with Sam', added=('Sam',)),
        Rewrite(name='acronym-at-a-start', old='She said', new='NASA said', added=('NASA',)),
        Rewrite(
            name='quote',
            old='"ship it"',
            new='"ship now"',
            added=('ship now',),
            dropped=('ship it',),
        ),
        Rewrite(name='quote-removed', old='said "ship it" and ', new='', dropped=('ship it',)),
        Rewrite(
            name='link',
            old='a.example/plan',
            new='a.example/plot',
            added=('https://a.example/plot?page=2',),
            dropped=('https://a.example/plan?page=2',),
        ),
        Rewrite(
            name='frontmatter',
            old='title: Launch',
            new='title: Start',
            added=('--- title: Start ---',),
            dropped=('--- title: Launch ---',),
        ),
        Rewrite(
            name='block-quote',
            old='> A quoted line.',
            new='> A new line.',
            added=('> A new line.',),
            dropped=('> A quoted line.',),
        ),
        Rewrite(
            name='fenced-code',
            old='make all\n```',
            new='make test\n```',
            added=('```sh make test ```',),
            dropped=('```sh make all ```',),
        ),
    ]
    return pytest.mark.parametrize('rewrite', [rewrite.param for rewrite in rewrites])


class TestCompareDocuments:
    texts = st.lists(st.sampled_from(FRAGMENTS), max_size=15).map(''.join)
    paragraphs = st.permutations(SOURCE.partition('---\n\n')[2].split('\n\n'))

    def compare(self, before: str, after: str) -> Comparison:
        return compare_documents(
            Document(source='before.md', text=before), Document(source='after.md', text=after)
        )

    def assert_differences(self, rewrite: Rewrite, *, faithful: bool) -> None:
        comparison = self.compare(SOURCE, rewrite.text)

        assert tuple(fact.value for fact in comparison.added) == rewrite.added
        assert tuple(fact.value for fact in comparison.dropped) == rewrite.dropped
        assert comparison.is_faithful is faithful

    @given(text=texts)
    def test_a_text_is_faithful_to_itself(self, text: str) -> None:
        comparison = self.compare(text, text)

        assert (comparison.added, comparison.dropped) == ((), ())

    @given(before=texts, after=texts)
    def test_what_one_direction_adds_the_other_drops(self, before: str, after: str) -> None:
        assert self.compare(before, after).added == self.compare(after, before).dropped

    @given(paragraphs=paragraphs)
    def test_the_order_of_the_paragraphs_does_not_matter(self, paragraphs: list[str]) -> None:
        comparison = self.compare(SOURCE.partition('---\n\n')[2], '\n\n'.join(paragraphs))

        assert (comparison.added, comparison.dropped) == ((), ())

    @harmless_rewrite_cases()
    def test_a_harmless_rewrite_has_no_differences(self, rewrite: Rewrite) -> None:
        self.assert_differences(rewrite, faithful=True)

    @droppable_fact_cases()
    def test_a_dropped_name_or_number_is_listed(self, rewrite: Rewrite) -> None:
        self.assert_differences(rewrite, faithful=True)

    @unfaithful_rewrite_cases()
    def test_an_invented_fact_or_changed_quotation_is_unfaithful(self, rewrite: Rewrite) -> None:
        self.assert_differences(rewrite, faithful=False)

    def test_a_fact_names_its_kind_and_line(self) -> None:
        (fact,) = self.compare('One.\n', 'One.\n\nIt has 40 rows.\n').added

        assert (fact.kind, fact.value, fact.line) == ('number', '40', 3)
