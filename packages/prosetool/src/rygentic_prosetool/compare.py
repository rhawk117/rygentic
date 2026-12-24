"""Finds the facts that a rewrite added to its source or dropped from it."""

from copy import replace
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec

from rygentic_prosetool.documents import shorten_excerpt
from rygentic_prosetool.facts import Fact, read_evidence, read_facts

if TYPE_CHECKING:
    from rygentic_prosetool.documents import Document
    from rygentic_prosetool.facts import FactKind

DROPPABLE: frozenset[FactKind] = frozenset({'number', 'name'})


class Comparison(msgspec.Struct, frozen=True, kw_only=True):
    before: str
    after: str
    added: tuple[Fact, ...]
    dropped: tuple[Fact, ...]

    @property
    def is_faithful(self) -> bool:
        return not self.added and all(fact.kind in DROPPABLE for fact in self.dropped)


def find_unmatched(text: str, other: str) -> tuple[Fact, ...]:
    evidence = read_evidence(other)
    first_mentions = {(fact.kind, fact.value): fact for fact in reversed(read_facts(text))}
    unmatched = (fact for fact in first_mentions.values() if not evidence.mentions(fact))
    return tuple(
        replace(fact, value=shorten_excerpt(fact.value))
        for fact in sorted(unmatched, key=attrgetter('line', 'kind', 'value'))
    )


def compare_documents(before: Document, after: Document) -> Comparison:
    return Comparison(
        before=before.source,
        after=after.source,
        added=find_unmatched(after.text, before.text),
        dropped=find_unmatched(before.text, after.text),
    )
