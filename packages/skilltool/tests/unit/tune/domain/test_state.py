from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.domain.state import start_loop
from rygentic_skilltool.tune.domain.values import Stage
from rygentic_skilltool.tune.errors import InvalidVerdictError, PacketNotPendingError

from packages.skilltool.tests.unit.tune.domain.runs import build_setup, judge_everything

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.state import LoopState


@pytest.fixture
def planned() -> LoopState:
    return start_loop(build_setup(7)).with_judging_planned()


@pytest.fixture
def proposing() -> LoopState:
    return judge_everything(start_loop(build_setup(9))).with_proposal_assigned()


class TestJudging:
    def test_planning_twice_adds_nothing(self, planned: LoopState) -> None:
        assert planned.with_judging_planned() == planned

    def test_a_wrong_number_of_verdicts_is_refused(self, planned: LoopState) -> None:
        record = planned.pending_judge_records[0]

        with pytest.raises(InvalidVerdictError):
            planned.with_verdicts(record.packet_id, [frozenset()] * 99)

    def test_an_unknown_packet_is_refused(self, planned: LoopState) -> None:
        with pytest.raises(PacketNotPendingError):
            planned.with_verdicts('j404-d0', [])

    @given(data=st.data())
    def test_a_partly_answered_packet_keeps_its_answers_and_the_rest_pending(
        self, data: st.DataObject
    ) -> None:
        planned = start_loop(build_setup(9, batch_size=4)).with_judging_planned()
        record = planned.pending_judge_records[0]
        answered = data.draw(st.frozensets(st.sampled_from(record.request_ids)))

        updated = planned.with_answers(
            record.packet_id, dict.fromkeys(answered, frozenset({'alpha'}))
        )

        pending = {
            request_id for left in updated.pending_judge_records for request_id in left.request_ids
        }
        assert updated.judging is not None
        assert updated.judging.judged_ids == answered
        assert pending == updated.setup.requests_by_id.keys() - answered

    def test_a_complete_baseline_moves_to_proposing(self, planned: LoopState) -> None:
        judged = judge_everything(planned)

        assert judged.stage is Stage.PROPOSING
        assert judged.judging is None
        assert judged.history.baseline == judged.history.accepted


class TestProposalCycle:
    description = 'Use for odd requests.'

    def propose(self, state: LoopState) -> LoopState:
        assert state.pending_proposal is not None
        return state.with_proposal(state.pending_proposal.packet_id, self.description)

    def test_assigning_twice_changes_nothing(self, proposing: LoopState) -> None:
        assert proposing.with_proposal_assigned() == proposing

    def test_a_proposal_starts_a_candidate_evaluation(self, proposing: LoopState) -> None:
        assert proposing.pending_proposal is not None

        candidate = self.propose(proposing)

        assert candidate.stage is Stage.JUDGING
        assert candidate.in_progress.tuned_skill == proposing.pending_proposal.skill
        assert candidate.pending_proposal is None

    def test_a_judged_candidate_is_recorded_as_a_round(self, proposing: LoopState) -> None:
        decided = judge_everything(self.propose(proposing))

        assert [played.description for played in decided.history.rounds] == [self.description]


class TestCompetitors:
    def test_the_tuned_skills_are_not_competitors(self) -> None:
        state = start_loop(build_setup(3))

        updated = state.with_competitors(frozenset({'alpha', 'gamma', 'beta'}))

        assert updated.competitors == ('gamma',)

    @given(batches=st.lists(st.frozensets(st.sampled_from(('zeta', 'mu', 'alpha', 'eta')))))
    def test_competitors_accumulate_in_sorted_order(self, batches: list[frozenset[str]]) -> None:
        state = start_loop(build_setup(3))
        for names in batches:
            state = state.with_competitors(names)

        assert state.competitors == tuple(sorted(frozenset().union(*batches) - {'alpha'}))
