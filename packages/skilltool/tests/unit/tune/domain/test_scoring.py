from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.domain.scoring import (
    Scorecard,
    jaccard,
    score_verdicts,
    skill_failures,
)
from rygentic_skilltool.tune.domain.values import Split

from packages.skilltool.tests.unit.tune.strategies import run_setups, verdicts_for

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_skilltool.tune.domain.scoring import (
        SkillFailures,
    )
    from rygentic_skilltool.tune.domain.setup import RunSetup


@dataclass(slots=True, kw_only=True, frozen=True)
class JudgedRequest:
    name: str
    expected: frozenset[str]
    chosen: frozenset[str]
    score: float
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def jaccard_cases() -> pytest.MarkDecorator:
    alpha = frozenset({'alpha'})
    nothing = frozenset[str]()
    abstained = JudgedRequest(name='correct-abstain', expected=nothing, chosen=nothing, score=1.0)
    missed = JudgedRequest(name='miss', expected=alpha, chosen=nothing, score=0.0)
    extra = JudgedRequest(name='extra', expected=alpha, chosen=alpha | {'beta'}, score=0.5)
    return pytest.mark.parametrize('judged', [abstained.param, missed.param, extra.param])


class TestJaccard:
    sets = st.frozensets(st.sampled_from('abcdef'))

    @given(expected=sets, chosen=sets)
    def test_score_is_symmetric_and_bounded(
        self, expected: frozenset[str], chosen: frozenset[str]
    ) -> None:
        score = jaccard(expected, chosen)

        assert 0.0 <= score <= 1.0
        assert score == jaccard(chosen, expected)
        assert (score == 1.0) is (expected == chosen)

    @jaccard_cases()
    def test_scores(self, judged: JudgedRequest) -> None:
        assert jaccard(judged.expected, judged.chosen) == pytest.approx(judged.score)


class TestScoreVerdicts:
    @given(st.data())
    def test_scores_stay_between_zero_and_one(self, data: st.DataObject) -> None:
        setup = data.draw(run_setups())
        card = score_verdicts(setup.examples, data.draw(verdicts_for(setup)))
        assert 0.0 <= card.train <= 1.0
        assert 0.0 <= card.validation <= 1.0

    @given(st.data())
    def test_expected_verdicts_score_perfectly(self, data: st.DataObject) -> None:
        examples = data.draw(run_setups()).examples
        perfect = {example.request_id: example.expected for example in examples}
        assert score_verdicts(examples, perfect) == Scorecard(train=1.0, validation=1.0)


class TestSkillFailures:
    def draw_failures(self, data: st.DataObject) -> tuple[RunSetup, SkillFailures]:
        setup = data.draw(run_setups())
        verdicts = data.draw(verdicts_for(setup))
        skill = data.draw(st.sampled_from(sorted(setup.skill_names)))
        return setup, skill_failures(setup.examples, verdicts, skill)

    @given(st.data())
    def test_failures_are_disjoint_training_requests(self, data: st.DataObject) -> None:
        setup, failures = self.draw_failures(data)
        train = {e.request for e in setup.examples if e.split is Split.TRAIN}
        assert not set(failures.missed) & set(failures.false_triggers)
        assert {*failures.missed, *failures.false_triggers} <= train

    @given(st.data())
    def test_f1_is_perfect_exactly_when_nothing_failed(self, data: st.DataObject) -> None:
        _setup, failures = self.draw_failures(data)
        assert 0.0 <= failures.f1 <= 1.0
        assert (failures.f1 == 1.0) is (failures.count == 0)
