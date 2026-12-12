from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_skilltool.tune.domain.scoring import score_verdicts
from rygentic_skilltool.tune.domain.values import Split, Stage
from rygentic_skilltool.tune.errors import (
    InvalidProposalError,
    InvalidSkillNameError,
    PacketNotPendingError,
    RunFinishedError,
    StateExistsError,
)
from rygentic_skilltool.tune.schemas import DoneWork, JudgeWork, ProposePacket

from packages.skilltool.tests.samples import TRIGGERS
from packages.skilltool.tests.unit.tune.services.runs import (
    create_memory_run,
    sample_options,
    sample_skill,
    start_request,
)

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

    from packages.skilltool.tests.agent import ScriptedAgent
    from packages.skilltool.tests.unit.tune.services.runs import MemoryRun, RunDriver


@dataclass(slots=True, kw_only=True, frozen=True)
class RefusedProposal:
    name: str
    description: str
    reason: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def refused_proposal_cases() -> pytest.MarkDecorator:
    cases = (
        ('blank', '   ', 'empty'),
        ('too-long', 'x' * 2000, 'longer than'),
        ('angle-brackets', 'Use for <xml> work', 'angle brackets'),
        ('delete-character', 'Use for\x7fwork', 'control characters'),
        ('next-line-character', 'Use for\x85work', 'control characters'),
    )
    params = tuple(
        RefusedProposal(name=name, description=description, reason=reason).param
        for name, description, reason in cases
    )
    return pytest.mark.parametrize('refused', params)


def encode_proposal(description: str) -> bytes:
    return msgspec.json.encode({'description': description})


@pytest.fixture
def judge_work(started_run: MemoryRun) -> JudgeWork:
    work = started_run.tuning.next_work()
    assert isinstance(work, JudgeWork)
    return work


@pytest.fixture
def propose_packet(run_driver: RunDriver) -> ProposePacket:
    assert run_driver.step() == 'judge'
    work = run_driver.run.tuning.next_work()
    assert isinstance(work, ProposePacket)
    return work


class TestFinishedRun:
    def test_the_validation_score_improves_over_the_baseline(self, finished_run: MemoryRun) -> None:
        history = finished_run.state.history
        examples = finished_run.state.setup.examples
        assert history.baseline is not None
        assert history.accepted is not None

        before = score_verdicts(examples, history.baseline.verdicts)
        after = score_verdicts(examples, history.accepted.verdicts)

        assert after.validation > before.validation

    def test_proposals_never_show_validation_requests(
        self, finished_run: MemoryRun, scripted_agent: ScriptedAgent
    ) -> None:
        examples = finished_run.state.setup.examples
        hidden = {example.request for example in examples if example.split is Split.VALIDATION}
        shown = {
            request
            for packet in scripted_agent.proposals
            for request in (*packet.missed, *packet.false_triggers)
        }

        assert shown
        assert not shown & hidden

    def test_an_answer_is_refused(self, finished_run: MemoryRun) -> None:
        with pytest.raises(RunFinishedError):
            finished_run.tuning.submit('p1-t0', encode_proposal('late'))

    def test_the_next_work_is_done(self, finished_run: MemoryRun) -> None:
        assert finished_run.state.stage is Stage.DONE
        assert isinstance(finished_run.tuning.next_work(), DoneWork)


class TestJudgeWork:
    def test_every_request_is_judged_exactly_once(
        self, started_run: MemoryRun, judge_work: JudgeWork
    ) -> None:
        published = [started_run.packets.packets[entry.packet_id] for entry in judge_work.packets]

        requests = [request for packet in published for request in packet.requests.values()]

        assert sorted(requests) == sorted(trigger.request for trigger in TRIGGERS)

    def test_asking_again_returns_the_same_packets(
        self, started_run: MemoryRun, judge_work: JudgeWork
    ) -> None:
        assert started_run.tuning.next_work() == judge_work

    @pytest.mark.usefixtures('judge_work')
    def test_an_answer_for_an_unknown_packet_is_refused(self, started_run: MemoryRun) -> None:
        with pytest.raises(PacketNotPendingError):
            started_run.tuning.submit('j999', b'{}')


class TestProposals:
    @refused_proposal_cases()
    def test_an_unusable_description_is_refused_and_changes_nothing(
        self, started_run: MemoryRun, propose_packet: ProposePacket, refused: RefusedProposal
    ) -> None:
        before = started_run.store.data

        with pytest.raises(InvalidProposalError, match=refused.reason):
            started_run.tuning.submit(
                propose_packet.packet_id, encode_proposal(refused.description)
            )

        assert started_run.store.data == before

    def test_the_current_description_is_refused(
        self, started_run: MemoryRun, propose_packet: ProposePacket
    ) -> None:
        answer = encode_proposal(propose_packet.current)

        with pytest.raises(InvalidProposalError, match='identical'):
            started_run.tuning.submit(propose_packet.packet_id, answer)

    def test_the_packet_lists_training_failures(self, propose_packet: ProposePacket) -> None:
        assert propose_packet.missed or propose_packet.false_triggers


class TestStart:
    def test_an_existing_run_is_kept(self, started_run: MemoryRun) -> None:
        with pytest.raises(StateExistsError):
            started_run.tuning.start(start_request(sample_options()))

    def test_an_answer_to_a_replaced_run_is_refused(
        self, started_run: MemoryRun, judge_work: JudgeWork, scripted_agent: ScriptedAgent
    ) -> None:
        stale = started_run.packets.packets[judge_work.packets[0].packet_id]
        answer = msgspec.json.encode(scripted_agent.judge(stale))
        started_run.tuning.start(start_request(sample_options(), force=True))
        started_run.tuning.next_work()

        with pytest.raises(PacketNotPendingError):
            started_run.tuning.submit(stale.packet_id, answer)

    def test_a_skill_name_that_is_a_path_is_refused(self) -> None:
        run = create_memory_run((sample_skill('../jira', 'Use for Jira.'),), TRIGGERS)

        with pytest.raises(InvalidSkillNameError):
            run.tuning.start(start_request(sample_options()))

        assert run.store.data is None
