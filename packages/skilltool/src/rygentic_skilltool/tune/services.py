"""The use cases behind the `tune` commands."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.collisions import Bm25CollisionDetector
from rygentic_skilltool.tune.domain.setup import RunSetup
from rygentic_skilltool.tune.domain.state import start_loop
from rygentic_skilltool.tune.domain.values import Stage
from rygentic_skilltool.tune.errors import (
    JudgeNotRoutedError,
    PacketNotPendingError,
    StateExistsError,
)
from rygentic_skilltool.tune.library.policy import SkillNamePolicy
from rygentic_skilltool.tune.library.repository import FileSkillRepository
from rygentic_skilltool.tune.policy import LoopOptionsPolicy, RunStagePolicy
from rygentic_skilltool.tune.report import MarkdownReport
from rygentic_skilltool.tune.schemas import (
    ApplyResult,
    DoneWork,
    JudgeWork,
    ProposalAnswer,
    RouteWork,
    applied_change,
    judge_packets,
    propose_packet,
    status_summary,
    verdicts_from_answer,
)
from rygentic_skilltool.tune.store import RandomRunIds, decode_answer
from rygentic_skilltool.tune.triggers.policy import TriggerSetPolicy
from rygentic_skilltool.tune.triggers.repository import YamlTriggerSetReader

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from rygentic_skilltool.tune.collisions import CollisionDetector
    from rygentic_skilltool.tune.domain.state import LoopState
    from rygentic_skilltool.tune.domain.values import Judge, LoopOptions, Skill
    from rygentic_skilltool.tune.errors import InvalidSkillNameError
    from rygentic_skilltool.tune.library.repository import SkillRepository
    from rygentic_skilltool.tune.routing.router import Router, RouterFactory
    from rygentic_skilltool.tune.schemas import JudgePacket, ProposePacket, StatusSummary, Work
    from rygentic_skilltool.tune.store import LoopStore, PacketPublisher, RunIdSource
    from rygentic_skilltool.tune.triggers.repository import TriggerSetReader

FINISHED = DoneWork(message='tuning finished; run `report`, then `apply`')
NOTHING_LEFT = DoneWork(message='no training failures remain; tuning finished')


@dataclass(slots=True, kw_only=True, frozen=True)
class StartRequest:
    skills: tuple[Path, ...]
    triggers: Path
    options: LoopOptions
    force: bool = False


def find_name_problem(skills: Sequence[Skill]) -> InvalidSkillNameError | None:
    policies = (SkillNamePolicy(name=skill.name) for skill in skills)
    problems = (policy.get_name_problem() for policy in policies)
    return next(filter(None, problems), None)


@dataclass(slots=True, kw_only=True, frozen=True)
class TuningService:
    store: LoopStore[LoopState]
    packets: PacketPublisher[JudgePacket]
    skills: SkillRepository = field(default_factory=FileSkillRepository)
    triggers: TriggerSetReader = field(default_factory=YamlTriggerSetReader)
    collisions: CollisionDetector = field(default_factory=Bm25CollisionDetector)
    run_ids: RunIdSource = field(default_factory=RandomRunIds)

    def start(self, request: StartRequest) -> StatusSummary:
        options = LoopOptionsPolicy(options=request.options)
        if problem := options.get_options_problem():
            raise problem

        with self.store.transaction() as session:
            if session.exists() and not request.force:
                raise StateExistsError(path=self.store.path)

            state = start_loop(self.load_setup(request))
            session.commit(state)

        return status_summary(state)

    def load_setup(self, request: StartRequest) -> RunSetup:
        examples = self.triggers.read(request.triggers, request.options)
        skills = self.skills.discover(request.skills)
        if problem := find_name_problem(skills):
            raise problem

        names = frozenset(skill.name for skill in skills)
        trigger_set = TriggerSetPolicy(examples=examples, skill_names=names)
        if problem := trigger_set.get_trigger_set_problem():
            raise problem

        return RunSetup(
            run_id=self.run_ids.new_id(),
            skills=skills,
            examples=examples,
            options=request.options,
        )

    def next_work(self) -> Work:
        with self.store.transaction() as session:
            state, work = self.plan_work(session.read())
            session.commit(state)

        return work

    def plan_work(self, state: LoopState) -> tuple[LoopState, Work]:
        if state.stage is Stage.JUDGING:
            return self.judging_work(state)

        if state.stage is Stage.PROPOSING:
            return self.proposal_work(state)

        return state, FINISHED

    def judging_work(self, state: LoopState) -> tuple[LoopState, JudgeWork | RouteWork]:
        planned = state.with_judging_planned()
        if planned.setup.options.judge.routed:
            remaining = len(planned.setup.examples) - len(planned.in_progress.verdicts)
            return planned, RouteWork(requests=remaining)

        published = self.packets.publish(judge_packets(planned))
        return planned, JudgeWork(packets=published)

    def proposal_work(
        self,
        state: LoopState,
    ) -> tuple[LoopState, ProposePacket | DoneWork]:
        assigned = state.with_proposal_assigned()
        collisions = self.collisions.find(assigned.accepted.descriptions)
        if not (packet := propose_packet(assigned, collisions)):
            return assigned, NOTHING_LEFT

        return assigned, packet

    def submit(self, packet_id: str, answer: bytes) -> StatusSummary:
        with self.store.transaction() as session:
            state = session.read()
            if problem := RunStagePolicy(stage=state.stage).get_finished_problem():
                raise problem

            updated = self.apply_answer(state, packet_id, answer)
            session.commit(updated)

        return status_summary(updated)

    def apply_answer(
        self,
        state: LoopState,
        packet_id: str,
        answer: bytes,
    ) -> LoopState:
        record = state.find_judge_record(packet_id)
        if record is not None:
            return state.with_verdicts(packet_id, verdicts_from_answer(record, answer))

        proposal = state.pending_proposal
        if proposal is None or proposal.packet_id != packet_id:
            raise PacketNotPendingError(packet_id=packet_id)

        decoded = decode_answer(packet_id, answer, ProposalAnswer)
        return state.with_proposal(packet_id, decoded.description)

    def status(self) -> StatusSummary:
        return status_summary(self.store.read())


@dataclass(slots=True, kw_only=True, frozen=True)
class RoutingService:
    store: LoopStore[LoopState]
    routers: Mapping[Judge, RouterFactory]

    async def route_pending(self) -> StatusSummary:
        with self.store.transaction() as session:
            state = session.read()
            if problem := RunStagePolicy(stage=state.stage).get_routing_problem():
                raise problem

            router = self.router_for(state)
            state = state.with_judging_planned()
            session.commit(state)
            for record in state.pending_judge_records:
                requests = state.setup.requests_for(record)
                batch = await router.route(state.in_progress.descriptions, requests)
                state = state.with_competitors(batch.competitors).with_answers(
                    record.packet_id, batch.verdicts
                )
                session.commit(state)
                if batch.failure:
                    raise batch.failure

        return status_summary(state)

    def router_for(self, state: LoopState) -> Router:
        judge = state.setup.options.judge
        if not (factory := self.routers.get(judge)):
            raise JudgeNotRoutedError(judge=judge)

        return factory.build(
            state.setup.skills,
            state.setup.options.routing,
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class PublishingService:
    store: LoopStore[LoopState]
    skills: SkillRepository = field(default_factory=FileSkillRepository)
    collisions: CollisionDetector = field(default_factory=Bm25CollisionDetector)

    def report(self) -> str:
        state = self.store.read()
        collisions = self.collisions.find(state.accepted.descriptions)
        report_card = MarkdownReport(state=state, collisions=collisions)
        return report_card.render()

    def apply(self, *, dry_run: bool) -> ApplyResult:
        state = self.store.read()
        final = state.accepted.descriptions
        targets = state.setup.changed(final)
        planned = [self.skills.plan_write(skill, final[skill.name]) for skill in targets]
        if not dry_run:
            for write in planned:
                write.commit()

        changes = tuple(applied_change(skill, final[skill.name]) for skill in targets)
        return ApplyResult(
            written=not dry_run,
            changes=changes,
        )

    def lint(self, locations: Sequence[Path]) -> list[str]:
        skills = self.skills.discover(locations)
        descriptions = {skill.name: skill.description for skill in skills}
        return [collision.describe() for collision in self.collisions.find(descriptions)]
