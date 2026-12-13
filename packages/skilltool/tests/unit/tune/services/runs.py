"""Tuning runs held in memory, and the host agent that plays them."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
from rygentic_skilltool.tune.domain.values import Judge, LoopOptions, Skill
from rygentic_skilltool.tune.schemas import JudgeWork, ProposePacket
from rygentic_skilltool.tune.services import (
    PublishingService,
    RoutingService,
    StartRequest,
    TuningService,
)

from packages.skilltool.tests.fakes import (
    MemoryLoopStore,
    MemoryPacketPublisher,
    MemorySkillRepository,
    MemoryTriggerSetReader,
    OverlapRouterFactory,
    SequentialRunIds,
)
from packages.skilltool.tests.samples import SKILLS, TRIGGERS

if TYPE_CHECKING:
    from collections.abc import Sequence

    from rygentic_skilltool.tune.domain.state import LoopState
    from rygentic_skilltool.tune.triggers.repository import TriggerEntry

    from packages.skilltool.tests.agent import ScriptedAgent

LIBRARY = Path('memory:skills')
TRIGGER_SET = Path('memory:triggers')
MAX_STEPS = 60


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryRun:
    store: MemoryLoopStore
    packets: MemoryPacketPublisher
    skills: MemorySkillRepository
    routers: OverlapRouterFactory
    tuning: TuningService
    routing: RoutingService
    publishing: PublishingService

    @property
    def state(self) -> LoopState:
        return self.store.read()


def sample_skill(name: str, description: str) -> Skill:
    return Skill(name=name, path=f'/{name}/SKILL.md', description=description)


def sample_skills() -> tuple[Skill, ...]:
    return tuple(sample_skill(name, description) for name, description in SKILLS)


def create_memory_run(skills: tuple[Skill, ...], triggers: Sequence[TriggerEntry]) -> MemoryRun:
    store = MemoryLoopStore()
    packets = MemoryPacketPublisher()
    library = MemorySkillRepository(libraries={LIBRARY: skills})
    routers = OverlapRouterFactory()
    tuning = TuningService(
        store=store,
        packets=packets,
        skills=library,
        triggers=MemoryTriggerSetReader(trigger_sets={TRIGGER_SET: triggers}),
        run_ids=SequentialRunIds(),
    )
    return MemoryRun(
        store=store,
        packets=packets,
        skills=library,
        routers=routers,
        tuning=tuning,
        routing=RoutingService(store=store, routers={Judge.CLAUDE_CODE: routers}),
        publishing=PublishingService(store=store, skills=library),
    )


def create_sample_run() -> MemoryRun:
    return create_memory_run(sample_skills(), TRIGGERS)


def start_request(options: LoopOptions, *, force: bool = False) -> StartRequest:
    return StartRequest(skills=(LIBRARY,), triggers=TRIGGER_SET, options=options, force=force)


def sample_options(judge: Judge = Judge.SUBAGENT, *, batch_size: int = 5) -> LoopOptions:
    return LoopOptions(judge=judge, batch_size=batch_size, max_rounds=6, patience=3, seed=7)


@dataclass(slots=True, kw_only=True, frozen=True)
class RunDriver:
    run: MemoryRun
    agent: ScriptedAgent

    def answer_judging(self, work: JudgeWork) -> None:
        for published in work.packets:
            answer = self.agent.judge(self.run.packets.packets[published.packet_id])
            self.run.tuning.submit(published.packet_id, msgspec.json.encode(answer))

    def answer_proposal(self, work: ProposePacket) -> None:
        proposal = {'description': self.agent.propose(work)}
        self.run.tuning.submit(work.packet_id, msgspec.json.encode(proposal))

    def step(self) -> str:
        work = self.run.tuning.next_work()
        if isinstance(work, JudgeWork):
            self.answer_judging(work)

        if isinstance(work, ProposePacket):
            self.answer_proposal(work)

        return work.kind

    def drive(self) -> None:
        kinds = (self.step() for _ in range(MAX_STEPS))
        assert 'done' in kinds
