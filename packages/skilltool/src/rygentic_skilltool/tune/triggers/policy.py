"""The rules a labeled trigger set has to meet before a run starts."""

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.domain.values import Split
from rygentic_skilltool.tune.errors import (
    DuplicateRequestError,
    EmptySplitError,
    UnknownSkillError,
)

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.values import TriggerExample

type TriggerSetProblem = UnknownSkillError | DuplicateRequestError | EmptySplitError


@dataclass(slots=True, kw_only=True, frozen=True)
class TriggerSetPolicy:
    examples: tuple[TriggerExample, ...]
    skill_names: frozenset[str]

    def get_duplicate_problem(self) -> DuplicateRequestError | None:
        counts = Counter(example.request for example in self.examples)
        repeated = (
            DuplicateRequestError(request=request) for request, count in counts.items() if count > 1
        )
        return next(repeated, None)

    def get_unknown_skill_problem(self) -> UnknownSkillError | None:
        unknown = (
            UnknownSkillError(request=example.request, skill=skill)
            for example in self.examples
            for skill in sorted(example.expected - self.skill_names)
        )
        return next(unknown, None)

    def get_empty_split_problem(self) -> EmptySplitError | None:
        present = {example.split for example in self.examples}
        missing = (EmptySplitError(split=split) for split in Split if split not in present)
        return next(missing, None)

    def get_trigger_set_problem(self) -> TriggerSetProblem | None:
        return (
            self.get_duplicate_problem()
            or self.get_unknown_skill_problem()
            or self.get_empty_split_problem()
        )
