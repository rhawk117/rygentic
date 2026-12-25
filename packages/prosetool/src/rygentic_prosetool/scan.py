"""Applies the rules to a document and reports where they cluster."""

from collections import Counter
from dataclasses import dataclass
from itertools import groupby
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec

from rygentic_prosetool.documents import shorten_excerpt
from rygentic_prosetool.passages import read_passages
from rygentic_prosetool.rule import Category
from rygentic_prosetool.rules.catalog import DEFAULT_RULES

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from rygentic_prosetool.documents import Document
    from rygentic_prosetool.passages import Passage, Passages
    from rygentic_prosetool.rule import Rule


@dataclass(slots=True, kw_only=True, frozen=True)
class ScanOptions:
    rules: tuple[Rule, ...] = DEFAULT_RULES
    cluster_threshold: int = 3


class Hit(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    rule_id: str
    name: str
    category: Category
    line: int
    column: int
    paragraph: int
    excerpt: str
    advisory: bool = False


class Cluster(msgspec.Struct, frozen=True, kw_only=True):
    paragraph: int
    rule_ids: tuple[str, ...]


class DocumentReport(msgspec.Struct, frozen=True, kw_only=True):
    source: str
    words: int
    hits_per_1000_words: float
    rule_counts: dict[str, int]
    clusters: tuple[Cluster, ...]
    hits: tuple[Hit, ...]


def match_rule(rule: Rule, passage: Passage) -> Iterator[Hit]:
    for match in rule.pattern.finditer(passage.text):
        position = passage.find_position(match.start())
        yield Hit(
            rule_id=rule.rule_id,
            name=rule.name,
            category=rule.category,
            line=position.line,
            column=position.column,
            paragraph=position.paragraph,
            excerpt=shorten_excerpt(match.group()),
            advisory=rule.advisory,
        )


def find_hits(passages: Passages, rules: Sequence[Rule]) -> list[Hit]:
    hits = (*match_rule(rule, passage) for rule in rules for passage in passages[rule.scope])
    return sorted(hits, key=attrgetter('line', 'column', 'rule_id'))


def find_clusters(hits: Sequence[Hit], threshold: int) -> Iterator[Cluster]:
    counted = (hit for hit in hits if not hit.advisory)
    clusters = (
        Cluster(paragraph=paragraph, rule_ids=tuple(sorted({hit.rule_id for hit in found})))
        for paragraph, found in groupby(counted, key=attrgetter('paragraph'))
    )
    return (cluster for cluster in clusters if len(cluster.rule_ids) >= threshold)


def measure_density(hits: int, words: int) -> float:
    return round(hits * 1000 / words, 1) if words else 0.0


def scan_document(document: Document, options: ScanOptions) -> DocumentReport:
    passages = read_passages(document.text)
    hits = find_hits(passages, options.rules)
    words = sum(len(passage.text.split()) for passage in passages['block'])
    return DocumentReport(
        source=document.source,
        words=words,
        hits_per_1000_words=measure_density(len(hits), words),
        rule_counts=dict(sorted(Counter(map(attrgetter('rule_id'), hits)).items())),
        clusters=tuple(find_clusters(hits, options.cluster_threshold)),
        hits=tuple(hits),
    )
