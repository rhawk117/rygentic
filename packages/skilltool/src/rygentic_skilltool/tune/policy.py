"""The rules a tuning run follows: what it accepts as input and when a round wins."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.domain.values import Stage
from rygentic_skilltool.tune.errors import (
    InvalidOptionsError,
    InvalidProposalError,
    InvalidVerdictError,
    NothingToRouteError,
    RunFinishedError,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Sequence

    from rygentic_skilltool.tune.domain.scoring import Scorecard
    from rygentic_skilltool.tune.domain.values import JudgeRecord, LoopOptions

FORBIDDEN_DESCRIPTION_CHARACTERS = frozenset('<>')

type Checks = Iterable[tuple[bool, str]]


def first_failure(checks: Checks) -> str | None:
    return next((message for failed, message in checks if failed), None)


@dataclass(slots=True, kw_only=True, frozen=True)
class RunStagePolicy:
    stage: Stage

    def get_finished_problem(self) -> RunFinishedError | None:
        if self.stage is not Stage.DONE:
            return None

        return RunFinishedError()

    def get_routing_problem(self) -> NothingToRouteError | None:
        if self.stage is Stage.JUDGING:
            return None

        return NothingToRouteError(stage=self.stage)


@dataclass(slots=True, kw_only=True, frozen=True)
class AnswerPolicy:
    record: JudgeRecord

    @property
    def answer_keys(self) -> tuple[str, ...]:
        return tuple(f'q{index}' for index, _ in enumerate(self.record.request_ids, start=1))

    def find_stray_skills(self, verdicts: Sequence[frozenset[str]]) -> list[str]:
        named = frozenset[str]().union(*verdicts)
        return sorted(named.difference(self.record.skill_order))

    def get_answer_keys_problem(self, keys: Collection[str]) -> InvalidVerdictError | None:
        expected = self.answer_keys
        if set(keys) == set(expected):
            return None

        return InvalidVerdictError(
            packet_id=self.record.packet_id,
            reason=f'answer keys must be exactly {list(expected)}',
        )

    def get_verdicts_problem(
        self, verdicts: Sequence[frozenset[str]]
    ) -> InvalidVerdictError | None:
        expected = len(self.record.request_ids)
        received = len(verdicts)
        if received != expected:
            return InvalidVerdictError(
                packet_id=self.record.packet_id,
                reason=f'expected {expected} verdicts, got {received}',
            )

        if stray := self.find_stray_skills(verdicts):
            return InvalidVerdictError(
                packet_id=self.record.packet_id,
                reason=f'unknown skill names {stray}',
            )

        return None


@dataclass(slots=True, kw_only=True, frozen=True)
class Proposal:
    description: str
    current: str
    when_to_use: str
    rejected: tuple[str, ...]

    @property
    def text(self) -> str:
        return self.description.strip()

    @property
    def listing_chars(self) -> int:
        return len(self.text) + len(self.when_to_use)


@dataclass(slots=True, kw_only=True, frozen=True)
class ProposalPolicy:
    proposal: Proposal
    options: LoopOptions

    @property
    def is_printable(self) -> bool:
        return all(char.isprintable() or char == '\n' for char in self.proposal.text)

    @property
    def has_forbidden_characters(self) -> bool:
        return not FORBIDDEN_DESCRIPTION_CHARACTERS.isdisjoint(self.proposal.text)

    @property
    def text_checks(self) -> Checks:
        text = self.proposal.text
        return (
            (not text, 'the description is empty'),
            (
                self.has_forbidden_characters,
                'angle brackets are not allowed in descriptions',
            ),
            (not self.is_printable, 'control characters are not allowed'),
            (
                text == self.proposal.current.strip(),
                'identical to the current description',
            ),
            (
                text in self.proposal.rejected,
                'this exact description was already tried and rejected',
            ),
        )

    @property
    def limit_checks(self) -> Checks:
        description_limit = self.options.max_description_chars
        listing_limit = self.options.max_listing_chars
        return (
            (
                len(self.proposal.text) > description_limit,
                f'longer than {description_limit} characters',
            ),
            (
                self.proposal.listing_chars > listing_limit,
                f'with when_to_use it passes the {listing_limit}-character listing limit',
            ),
        )

    def get_proposal_problem(self) -> InvalidProposalError | None:
        reason = first_failure((*self.text_checks, *self.limit_checks))
        if reason is None:
            return None

        return InvalidProposalError(reason=reason)


@dataclass(slots=True, kw_only=True, frozen=True)
class RoundPolicy:
    current: Scorecard
    challenger: Scorecard
    options: LoopOptions

    @property
    def validation_gain(self) -> float:
        return self.challenger.validation - self.current.validation

    @property
    def is_won(self) -> bool:
        if self.validation_gain > self.options.min_gain:
            return True

        return self.validation_gain >= 0 and self.challenger.train > self.current.train


@dataclass(slots=True, kw_only=True, frozen=True)
class RunBudgetPolicy:
    rounds: int
    stale_rounds: int
    options: LoopOptions

    @property
    def is_exhausted(self) -> bool:
        out_of_rounds = self.rounds >= self.options.max_rounds
        out_of_patience = self.stale_rounds >= self.options.patience
        return out_of_rounds or out_of_patience


@dataclass(slots=True, kw_only=True, frozen=True)
class LoopOptionsPolicy:
    options: LoopOptions

    @property
    def option_checks(self) -> Checks:
        options = self.options
        return (
            (options.batch_size < 1, '--batch-size must be at least 1'),
            (options.max_rounds < 1, '--max-rounds must be at least 1'),
            (options.patience < 1, '--patience must be at least 1'),
            (
                not 0 < options.validation_fraction < 1,
                '--validation-fraction must be between 0 and 1',
            ),
            (options.routing.concurrency < 1, '--concurrency must be at least 1'),
            (options.routing.timeout_seconds <= 0, '--timeout must be positive'),
            (
                options.max_description_chars < 1,
                'max description length must be positive',
            ),
        )

    def get_options_problem(self) -> InvalidOptionsError | None:
        reason = first_failure(self.option_checks)
        if reason is None:
            return None

        return InvalidOptionsError(reason=reason)
