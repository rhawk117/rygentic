"""The rounds played so far and which evaluation is currently the best."""

from collections import Counter
from dataclasses import dataclass
from operator import attrgetter
from typing import TYPE_CHECKING, Self

import msgspec
from msgspec.structs import replace

from rygentic_skilltool.tune.domain.scoring import score_verdicts
from rygentic_skilltool.tune.domain.values import Evaluation, RoundResult, Stage
from rygentic_skilltool.tune.policy import RoundPolicy, RunBudgetPolicy

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_skilltool.tune.domain.scoring import SkillFailures
    from rygentic_skilltool.tune.domain.setup import RunSetup
    from rygentic_skilltool.tune.domain.values import LoopOptions


@dataclass(slots=True, kw_only=True, frozen=True)
class RankedFailure:
    failures: SkillFailures
    attempts: int

    @property
    def priority(self) -> tuple[float, int, str]:
        return self.failures.f1, self.attempts, self.failures.skill


class History(msgspec.Struct, frozen=True, kw_only=True):
    baseline: Evaluation | None = None
    accepted: Evaluation | None = None
    rounds: tuple[RoundResult, ...] = ()
    stale_rounds: int = 0

    @property
    def attempts(self) -> Counter[str]:
        return Counter(result.skill for result in self.rounds)

    def rejected_descriptions(self, skill: str) -> tuple[str, ...]:
        return tuple(
            result.description
            for result in self.rounds
            if result.skill == skill and not result.accepted
        )

    def with_baseline(self, evaluation: Evaluation) -> Self:
        return replace(self, baseline=evaluation, accepted=evaluation)

    def with_candidate(self, candidate: Evaluation, setup: RunSetup) -> Self:
        if self.accepted is None or candidate.tuned_skill is None:
            return self.with_baseline(candidate)

        skill = candidate.tuned_skill
        current = score_verdicts(setup.examples, self.accepted.verdicts)
        challenger = score_verdicts(setup.examples, candidate.verdicts)
        policy = RoundPolicy(current=current, challenger=challenger, options=setup.options)
        won = policy.is_won

        result = RoundResult(
            number=len(self.rounds) + 1,
            skill=skill,
            description=candidate.descriptions[skill],
            train=challenger.train,
            validation=challenger.validation,
            accepted=won,
        )

        played = (*self.rounds, result)
        if won:
            return replace(
                self,
                accepted=candidate,
                rounds=played,
                stale_rounds=0,
            )

        return replace(self, rounds=played, stale_rounds=self.stale_rounds + 1)

    def next_stage(self, options: LoopOptions) -> Stage:
        budget = RunBudgetPolicy(
            rounds=len(self.rounds),
            stale_rounds=self.stale_rounds,
            options=options,
        )
        return Stage.DONE if budget.is_exhausted else Stage.PROPOSING

    def weakest(self, failures: Sequence[SkillFailures]) -> str | None:
        attempts = self.attempts
        ranked = [
            RankedFailure(failures=item, attempts=attempts[item.skill])
            for item in failures
            if item.count
        ]
        best = min(ranked, key=attrgetter('priority'), default=None)
        if best is None:
            return None

        return best.failures.skill
