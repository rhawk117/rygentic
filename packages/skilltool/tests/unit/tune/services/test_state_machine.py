"""Any order of agent moves, valid and invalid, keeps a tuning run sound."""

from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec
from hypothesis import assume
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)
from rygentic_skilltool.tune.domain.scoring import score_verdicts
from rygentic_skilltool.tune.domain.values import Split
from rygentic_skilltool.tune.errors import (
    InvalidProposalError,
    InvalidVerdictError,
    MalformedAnswerError,
    PacketNotPendingError,
    RunFinishedError,
)
from rygentic_skilltool.tune.schemas import ProposalAnswer, ProposePacket
from rygentic_skilltool.tune.wiring import STATE_CODEC

from packages.skilltool.tests.unit.tune.services.played_run import PlayedRun, progress
from packages.skilltool.tests.unit.tune.services.runs import create_memory_run, start_request
from packages.skilltool.tests.unit.tune.strategies import (
    LOOP_OPTIONS,
    invalid_proposals,
    judge_answers,
    malformed_judge_answers,
    skill_libraries,
    trigger_entries,
)

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.values import LoopOptions


class TuningRunInvariants(RuleBasedStateMachine):
    played: PlayedRun

    @invariant()
    def the_run_only_moves_forward(self) -> None:
        previous = self.played.previous_in_run
        if previous is not None:
            assert progress(previous) <= progress(self.played.state)
            assert previous.packet_counter <= self.played.state.packet_counter

    @invariant()
    def pending_packet_ids_are_unique(self) -> None:
        pending = self.played.pending_packet_ids
        assert len(pending) == len(set(pending))

    @invariant()
    def accepted_validation_never_decreases(self) -> None:
        state = self.played.state
        history = state.history
        if history.baseline is not None:
            baseline = score_verdicts(state.setup.examples, history.baseline.verdicts)
            accepted = (entry.validation for entry in history.rounds if entry.accepted)
            scores = [baseline.validation, *accepted]
            assert scores == sorted(scores)

    @invariant()
    def rounds_stay_within_the_budget(self) -> None:
        state = self.played.state
        assert len(state.history.rounds) <= state.setup.options.max_rounds

    @invariant()
    def proposals_hide_validation_requests(self) -> None:
        work = self.played.last_work
        if isinstance(work, ProposePacket):
            examples = self.played.state.setup.examples
            hidden = {entry.request for entry in examples if entry.split is Split.VALIDATION}
            assert not hidden & {*work.missed, *work.false_triggers}

    @invariant()
    def the_state_round_trips_through_json(self) -> None:
        state = self.played.state
        assert STATE_CODEC.decode(STATE_CODEC.encode(state)) == state


class TuningMachine(TuningRunInvariants):
    unknown_packet_ids = st.one_of(
        st.from_regex(r'[jp][0-9]{1,3}-x[0-9]', fullmatch=True), st.text(max_size=8)
    )
    stale_answers = st.sampled_from((b'{"q1": []}', b'{"description": "Use for anything."}'))
    fresh_descriptions = st.from_regex(r'Use for [a-z ]{1,30}\.', fullmatch=True)

    @initialize(data=st.data(), options=LOOP_OPTIONS)
    def start(self, data: st.DataObject, options: LoopOptions) -> None:
        skills = data.draw(skill_libraries())
        run = create_memory_run(skills, data.draw(trigger_entries(skills)))
        run.tuning.start(start_request(options))
        self.played = PlayedRun(run=run, options=options)

    @rule()
    def ask_for_next_work(self) -> None:
        self.played.next_work()

    @precondition(attrgetter('played.judge_packets'))
    @rule(data=st.data())
    def judge_correctly(self, data: st.DataObject) -> None:
        packet = data.draw(st.sampled_from(self.played.judge_packets))
        answer = msgspec.json.encode(data.draw(judge_answers(packet)))

        assert self.played.submit(packet.packet_id, answer) is None

    @precondition(attrgetter('played.judge_packets'))
    @rule(data=st.data())
    def judge_malformed(self, data: st.DataObject) -> None:
        packet = data.draw(st.sampled_from(self.played.judge_packets))
        answer = data.draw(malformed_judge_answers(packet))

        refusal = self.played.submit(packet.packet_id, answer)

        assert isinstance(refusal, InvalidVerdictError | MalformedAnswerError)

    @rule(packet_id=unknown_packet_ids, answer=stale_answers)
    def answer_unknown_packet(self, packet_id: str, answer: bytes) -> None:
        assume(packet_id not in self.played.pending_packet_ids)

        refusal = self.played.submit(packet_id, answer)

        assert isinstance(refusal, PacketNotPendingError | RunFinishedError)

    @rule(data=st.data(), answer=stale_answers)
    def answer_stale_packet(self, data: st.DataObject, answer: bytes) -> None:
        stale = self.played.issued.difference(self.played.pending_packet_ids)
        assume(stale)

        refusal = self.played.submit(data.draw(st.sampled_from(sorted(stale))), answer)

        assert isinstance(refusal, PacketNotPendingError | RunFinishedError)

    @precondition(attrgetter('played.proposal'))
    @rule(description=fresh_descriptions)
    def propose_valid(self, description: str) -> None:
        packet = self.played.proposal
        assert packet is not None
        assume(description not in {packet.current, *packet.rejected})
        answer = msgspec.json.encode(ProposalAnswer(description=description))

        assert self.played.submit(packet.packet_id, answer) is None

    @precondition(attrgetter('played.proposal'))
    @rule(data=st.data())
    def propose_invalid(self, data: st.DataObject) -> None:
        packet = self.played.proposal
        assert packet is not None
        description = data.draw(invalid_proposals(packet))
        answer = msgspec.json.encode(ProposalAnswer(description=description))

        refusal = self.played.submit(packet.packet_id, answer)

        assert isinstance(refusal, InvalidProposalError)

    @precondition(attrgetter('played.can_restart'))
    @rule()
    def restart_with_force(self) -> None:
        self.played.restart()


def test_any_order_of_agent_moves_keeps_the_run_sound() -> None:
    run_state_machine_as_test(TuningMachine)
