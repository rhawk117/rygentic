import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.collisions import (
    Bm25CollisionDetector,
    build_overlap_matrix,
    tokenize,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from _pytest.mark import ParameterSet


@dataclass(slots=True, kw_only=True, frozen=True)
class Tokenized:
    name: str
    text: str
    tokens: tuple[str, ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def tokenize_cases() -> pytest.MarkDecorator:
    lowercase = Tokenized(name='lowercases', text='Alpha BETA', tokens=('alpha', 'beta'))
    stopwords = Tokenized(
        name='drops-stopwords',
        text='the quick fox and a lazy dog',
        tokens=('quick', 'fox', 'lazy', 'dog'),
    )
    single = Tokenized(name='drops-single-characters', text='x y ab cd', tokens=('ab', 'cd'))
    return pytest.mark.parametrize('case', [lowercase.param, stopwords.param, single.param])


@dataclass(slots=True, kw_only=True, frozen=True)
class Threshold:
    name: str
    value: float
    found: int
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def threshold_cases() -> pytest.MarkDecorator:
    above = Threshold(name='above-every-overlap', value=0.4, found=0)
    shared = Threshold(name='only-the-shared-pair', value=0.3, found=1)
    zero = Threshold(name='every-pair', value=0.0, found=3)
    return pytest.mark.parametrize('threshold', [above.param, shared.param, zero.param])


@tokenize_cases()
def test_tokenize_normalizes_text(case: Tokenized) -> None:
    assert tokenize(case.text) == case.tokens


class TestHandComputedOverlap:
    document_count = 2
    k1 = 1.5
    b = 0.75
    descriptions: Mapping[str, str] = {'a': 'foo bar', 'b': 'foo baz'}

    def idf(self, document_frequency: int) -> float:
        count = self.document_count
        return math.log(1 + (count - document_frequency + 0.5) / (document_frequency + 0.5))

    def term_score(
        self, term_frequency: int, document_frequency: int, relative_length: float
    ) -> float:
        damping = self.k1 * (1 - self.b + self.b * relative_length)
        numerator = self.idf(document_frequency) * term_frequency * (self.k1 + 1)
        return numerator / (term_frequency + damping)

    def test_overlap_matches_a_hand_computed_bm25_score(self) -> None:
        matrix = build_overlap_matrix(self.descriptions)
        score_a_on_a = self.term_score(1, 2, 1.0) + self.term_score(1, 1, 1.0)
        score_a_on_b = self.term_score(1, 2, 1.0)
        expected_overlap = score_a_on_b / score_a_on_a

        collision = matrix.collision(0, 1)

        assert collision.first == 'a'
        assert collision.second == 'b'
        assert collision.shared_terms == ('foo',)
        assert collision.overlap == pytest.approx(expected_overlap)


class TestThreshold:
    descriptions: Mapping[str, str] = {'a': 'foo bar', 'b': 'foo baz', 'c': 'qux quux'}

    @threshold_cases()
    def test_only_collisions_at_the_threshold_are_found(self, threshold: Threshold) -> None:
        detector = Bm25CollisionDetector(threshold=threshold.value)

        assert len(detector.find(self.descriptions)) == threshold.found


class TestCollisionLaws:
    words = ('alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'eta', 'theta')
    names = st.from_regex(r'[a-z]{2,6}', fullmatch=True)
    phrases = st.lists(st.sampled_from(words), min_size=1, max_size=4, unique=True).map(' '.join)
    libraries = st.dictionaries(names, phrases, max_size=5)
    distinct_name_pairs = st.lists(names, min_size=2, max_size=2, unique=True)

    @given(descriptions=libraries)
    def test_overlap_is_never_negative(self, descriptions: dict[str, str]) -> None:
        collisions = Bm25CollisionDetector(threshold=0.0).find(descriptions)
        assert all(collision.overlap >= 0.0 for collision in collisions)

    @given(descriptions=libraries)
    def test_collisions_are_sorted_by_overlap_descending(
        self, descriptions: dict[str, str]
    ) -> None:
        collisions = Bm25CollisionDetector(threshold=0.0).find(descriptions)
        overlaps = [collision.overlap for collision in collisions]
        assert overlaps == sorted(overlaps, reverse=True)

    @given(descriptions=st.dictionaries(names, phrases, max_size=1))
    def test_fewer_than_two_skills_has_no_collisions(self, descriptions: dict[str, str]) -> None:
        assert Bm25CollisionDetector().find(descriptions) == []

    @given(pair=distinct_name_pairs, phrase=phrases)
    def test_identical_descriptions_have_overlap_one(self, pair: list[str], phrase: str) -> None:
        first, second = pair
        collisions = Bm25CollisionDetector(threshold=0.0).find({first: phrase, second: phrase})
        assert [collision.overlap for collision in collisions] == [1.0]

    def test_disjoint_vocabularies_have_overlap_zero(self) -> None:
        descriptions = {'a': 'alpha beta', 'b': 'gamma delta'}
        collisions = Bm25CollisionDetector(threshold=0.0).find(descriptions)
        assert [collision.overlap for collision in collisions] == [0.0]

    def test_stopword_only_description_overlaps_nothing_without_dividing_by_zero(self) -> None:
        descriptions = {'empty': 'the a an', 'other': 'alpha beta'}
        collisions = Bm25CollisionDetector(threshold=0.0).find(descriptions)
        assert [collision.overlap for collision in collisions] == [0.0]
