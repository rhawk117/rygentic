"""The tuning loop as an immutable state with one method per transition."""

from typing import TYPE_CHECKING, Self

import msgspec
from msgspec.structs import replace

from rygentic_skilltool.tune.domain.history import History
from rygentic_skilltool.tune.domain.judging import Judging
from rygentic_skilltool.tune.domain.scoring import skill_failures
from rygentic_skilltool.tune.domain.setup import RunSetup
from rygentic_skilltool.tune.domain.values import Evaluation, ProposalRecord, Stage
from rygentic_skilltool.tune.errors import PacketNotPendingError
from rygentic_skilltool.tune.policy import (
    AnswerPolicy,
    Proposal,
    ProposalPolicy,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from rygentic_skilltool.tune.domain.scoring import SkillFailures
    from rygentic_skilltool.tune.domain.values import JudgeRecord


class LoopState(msgspec.Struct, frozen=True, kw_only=True):
    setup: RunSetup
    stage: Stage
    judging: Judging | None = None
    history: History = msgspec.field(default_factory=History)
    pending_proposal: ProposalRecord | None = None
    packet_counter: int = 0
    competitors: tuple[str, ...] = ()

    @property
    def in_progress(self) -> Evaluation:
        if self.judging is not None:
            return self.judging.evaluation

        return Evaluation(descriptions=self.setup.original_descriptions)

    @property
    def accepted(self) -> Evaluation:
        if self.history.accepted is not None:
            return self.history.accepted

        return Evaluation(descriptions=self.setup.original_descriptions)

    @property
    def pending_judge_records(self) -> tuple[JudgeRecord, ...]:
        if self.judging is None:
            return ()

        return self.judging.pending

    def with_judging_planned(self) -> Self:
        judging = self.judging or Judging(evaluation=self.in_progress)
        assigned = judging.assigned_ids

        unassigned = [
            example.request_id
            for example in self.setup.examples
            if example.request_id not in assigned
        ]

        records = self.setup.plan_records(self.packet_counter + 1, unassigned)
        return replace(
            self,
            judging=judging.with_records(records),
            packet_counter=self.packet_counter + len(records),
        )

    def find_judge_record(self, packet_id: str) -> JudgeRecord | None:
        matching = (
            record for record in self.pending_judge_records if record.packet_id == packet_id
        )
        return next(matching, None)

    def with_verdicts(self, packet_id: str, verdicts: Sequence[frozenset[str]]) -> Self:
        record = self.find_judge_record(packet_id)
        if record is None:
            raise PacketNotPendingError(packet_id=packet_id)

        policy = AnswerPolicy(record=record)
        if problem := policy.get_verdicts_problem(verdicts):
            raise problem

        answered = dict(zip(record.request_ids, verdicts, strict=True))
        return self.with_answers(packet_id, answered)

    def with_answers(self, packet_id: str, answered: Mapping[str, frozenset[str]]) -> Self:
        judging = self.judging
        if judging is None or self.find_judge_record(packet_id) is None:
            raise PacketNotPendingError(packet_id=packet_id)

        updated = judging.with_answers(answered)
        if not updated.is_complete(len(self.setup.examples)):
            return replace(self, judging=updated)

        history = self.history.with_candidate(updated.evaluation, self.setup)
        return replace(
            self,
            stage=history.next_stage(self.setup.options),
            judging=None,
            history=history,
        )

    def with_competitors(self, names: frozenset[str]) -> Self:
        merged_competitors = set(self.competitors) | (names - self.setup.skill_names)
        merged = sorted(merged_competitors)
        return replace(self, competitors=tuple(merged))

    def with_proposal_assigned(self) -> Self:
        if self.pending_proposal is not None:
            return self

        failures = [failures_for(self, skill) for skill in self.setup.skill_names]
        target = self.history.weakest(failures)
        if target is None:
            return replace(self, stage=Stage.DONE)

        number = self.packet_counter + 1
        record = ProposalRecord(
            packet_id=self.setup.packet_id('p', number),
            skill=target,
        )

        return replace(self, pending_proposal=record, packet_counter=number)

    def with_proposal(self, packet_id: str, description: str) -> Self:
        record = self.pending_proposal
        if record is None or record.packet_id != packet_id:
            raise PacketNotPendingError(packet_id=packet_id)

        proposal = draft_proposal(self, record, description)
        policy = ProposalPolicy(proposal=proposal, options=self.setup.options)
        if problem := policy.get_proposal_problem():
            raise problem

        descriptions = {**self.accepted.descriptions, record.skill: proposal.text}
        candidate = Evaluation(descriptions=descriptions, tuned_skill=record.skill)
        judging = Judging(evaluation=candidate)
        return replace(
            self,
            stage=Stage.JUDGING,
            judging=judging,
            pending_proposal=None,
        )


def failures_for(state: LoopState, skill: str) -> SkillFailures:
    return skill_failures(state.setup.examples, state.accepted.verdicts, skill)


def draft_proposal(state: LoopState, record: ProposalRecord, description: str) -> Proposal:
    return Proposal(
        description=description,
        current=state.accepted.descriptions[record.skill],
        when_to_use=state.setup.skills_by_name[record.skill].when_to_use,
        rejected=state.history.rejected_descriptions(record.skill),
    )


def start_loop(setup: RunSetup) -> LoopState:
    baseline = Evaluation(descriptions=setup.original_descriptions)
    return LoopState(
        setup=setup,
        stage=Stage.JUDGING,
        judging=Judging(evaluation=baseline),
    )
