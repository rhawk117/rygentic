from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.tune.domain.values import Split, TriggerExample
from rygentic_skilltool.tune.errors import (
    DuplicateRequestError,
    EmptySplitError,
    UnknownSkillError,
)
from rygentic_skilltool.tune.triggers.policy import TriggerSetPolicy

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


def create_example(request: str, split: Split, *skills: str) -> TriggerExample:
    return TriggerExample(
        request_id=request, request=request, expected=frozenset(skills), split=split
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class RefusedTriggerSet:
    name: str
    examples: tuple[TriggerExample, ...]
    problem_type: type[Exception]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def refused_trigger_set_cases() -> pytest.MarkDecorator:
    train = create_example('a', Split.TRAIN, 'jira')
    validation = create_example('b', Split.VALIDATION)
    unknown_skill = RefusedTriggerSet(
        name='unknown-skill',
        examples=(train, validation, create_example('c', Split.TRAIN, 'nope')),
        problem_type=UnknownSkillError,
    )
    duplicate = RefusedTriggerSet(
        name='duplicate-request',
        examples=(train, validation, create_example('a', Split.VALIDATION)),
        problem_type=DuplicateRequestError,
    )
    no_validation = RefusedTriggerSet(
        name='no-validation', examples=(train,), problem_type=EmptySplitError
    )
    no_training = RefusedTriggerSet(
        name='no-training', examples=(validation,), problem_type=EmptySplitError
    )
    return pytest.mark.parametrize(
        'refused',
        [unknown_skill.param, duplicate.param, no_validation.param, no_training.param],
    )


class TestTriggerSetPolicy:
    valid = (create_example('a', Split.TRAIN, 'jira'), create_example('b', Split.VALIDATION))

    def find_problem(self, examples: tuple[TriggerExample, ...]) -> Exception | None:
        policy = TriggerSetPolicy(examples=examples, skill_names=frozenset({'jira'}))
        return policy.get_trigger_set_problem()

    @refused_trigger_set_cases()
    def test_a_set_that_cannot_be_scored_is_refused(self, refused: RefusedTriggerSet) -> None:
        assert type(self.find_problem(refused.examples)) is refused.problem_type

    def test_a_valid_set_has_no_problem(self) -> None:
        assert self.find_problem(self.valid) is None
