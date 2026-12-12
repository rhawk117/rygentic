"""A memory run that remembers its last step, for checking what one step may change."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.domain.values import Stage
from rygentic_skilltool.tune.errors import TuneError
from rygentic_skilltool.tune.schemas import JudgeWork, ProposePacket, status_summary

from packages.skilltool.tests.unit.tune.services.runs import start_request

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.state import LoopState
    from rygentic_skilltool.tune.domain.values import LoopOptions
    from rygentic_skilltool.tune.schemas import JudgePacket, Work

    from packages.skilltool.tests.unit.tune.services.runs import MemoryRun

STAGE_ORDER = (Stage.PROPOSING, Stage.JUDGING, Stage.DONE)


def progress(state: LoopState) -> tuple[int, int]:
    history = state.history
    evaluations = len(history.rounds) + int(history.baseline is not None)
    return evaluations, STAGE_ORDER.index(state.stage)


def issued_packet_ids(work: Work) -> set[str]:
    if isinstance(work, JudgeWork):
        return {published.packet_id for published in work.packets}

    if isinstance(work, ProposePacket):
        return {work.packet_id}

    return set()


@dataclass(slots=True, kw_only=True)
class PlayedRun:
    run: MemoryRun
    options: LoopOptions
    previous: LoopState | None = None
    last_work: Work | None = None
    issued: set[str] = field(default_factory=set)
    restarted: bool = False

    @property
    def state(self) -> LoopState:
        return self.run.state

    @property
    def previous_in_run(self) -> LoopState | None:
        previous = self.previous
        if previous is None or previous.setup.run_id != self.state.setup.run_id:
            return None

        return previous

    @property
    def pending_packet_ids(self) -> tuple[str, ...]:
        return status_summary(self.state).pending_packets

    @property
    def judge_packets(self) -> tuple[JudgePacket, ...]:
        published = self.run.packets.packets
        records = self.state.pending_judge_records
        return tuple(published[record.packet_id] for record in records)

    @property
    def proposal(self) -> ProposePacket | None:
        work = self.last_work
        if not isinstance(work, ProposePacket) or work.packet_id not in self.pending_packet_ids:
            return None

        return work

    @property
    def can_restart(self) -> bool:
        return not self.restarted and self.state.history.baseline is not None

    def next_work(self) -> None:
        self.previous = self.state
        self.last_work = self.run.tuning.next_work()
        self.issued |= issued_packet_ids(self.last_work)

    def submit(self, packet_id: str, answer: bytes) -> TuneError | None:
        self.previous = self.state
        stored = self.run.store.data
        try:
            self.run.tuning.submit(packet_id, answer)
        except TuneError as refusal:
            assert self.run.store.data == stored
            return refusal

        assert self.previous.stage is not Stage.DONE
        return None

    def restart(self) -> None:
        self.previous = self.state
        self.run.tuning.start(start_request(self.options, force=True))
        self.last_work = None
        self.restarted = True
