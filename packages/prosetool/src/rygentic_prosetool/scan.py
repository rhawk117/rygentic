"""Applies the rules to a document and reports where they cluster."""

from collections import Counter
from dataclasses import dataclass
from itertools import groupby
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec

from rygentic_prosetool.prose import select_prose
from rygentic_prosetool.rule import Category
from rygentic_prosetool.rules.catalog import DEFAULT_RULES

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from rygentic_prosetool.prose import ProseLine
    from rygentic_prosetool.rule import Rule

EXCERPT_LIMIT = 80


@dataclass(slots=True, kw_only=True, frozen=True)
class Document:
    source: str
    text: str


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


def match_rule(rule: Rule, line: ProseLine) -> Iterator[Hit]:
    return (
        Hit(
            rule_id=rule.rule_id,
            name=rule.name,
            category=rule.category,
            line=line.number,
            column=match.start() + 1,
            paragraph=line.paragraph,
            excerpt=match.group().strip()[:EXCERPT_LIMIT],
        )
        for match in rule.pattern.finditer(line.text)
    )


def find_hits(prose: Sequence[ProseLine], rules: Sequence[Rule]) -> list[Hit]:
    hits = (hit for line in prose for rule in rules for hit in match_rule(rule, line))
    return sorted(hits, key=attrgetter('line', 'column', 'rule_id'))


def find_clusters(hits: Sequence[Hit], threshold: int) -> Iterator[Cluster]:
    paragraphs = groupby(hits, key=attrgetter('paragraph'))
    clusters = (
        Cluster(paragraph=paragraph, rule_ids=tuple(sorted({hit.rule_id for hit in found})))
        for paragraph, found in paragraphs
    )
    return (cluster for cluster in clusters if len(cluster.rule_ids) >= threshold)


def measure_density(hits: int, words: int) -> float:
    return round(hits * 1000 / words, 1) if words else 0.0


def scan_document(document: Document, options: ScanOptions) -> DocumentReport:
    prose = list(select_prose(document.text))
    hits = find_hits(prose, options.rules)
    words = sum(len(line.text.split()) for line in prose)
    return DocumentReport(
        source=document.source,
        words=words,
        hits_per_1000_words=measure_density(len(hits), words),
        rule_counts=dict(sorted(Counter(map(attrgetter('rule_id'), hits)).items())),
        clusters=tuple(find_clusters(hits, options.cluster_threshold)),
        hits=tuple(hits),
    )
