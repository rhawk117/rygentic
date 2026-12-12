from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.domain.setup import RunSetup
from rygentic_skilltool.tune.domain.state import start_loop
from rygentic_skilltool.tune.domain.values import (
    JudgeRecord,
    LoopOptions,
    Skill,
    Split,
    TriggerExample,
)
from rygentic_skilltool.tune.errors import MalformedAnswerError
from rygentic_skilltool.tune.schemas import judge_packets, propose_packet, verdicts_from_answer

from packages.skilltool.tests.unit.tune.strategies import broken_json

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.state import LoopState

    from packages.skilltool.tests.agent import JudgeAnswer

type Rows = list[frozenset[str]]

ALPHA = Skill(
    name='alpha',
    path='/alpha/SKILL.md',
    description='Use for alpha work.',
    when_to_use='When the user mentions alpha.',
)
BETA = Skill(name='beta', path='/beta/SKILL.md', description='Use for beta work.')
TRAIN = TriggerExample(
    request_id='r1', request='alpha please', expected=frozenset({'alpha'}), split=Split.TRAIN
)
VALIDATION = TriggerExample(
    request_id='r2', request='beta please', expected=frozenset({'beta'}), split=Split.VALIDATION
)


@pytest.fixture
def judging() -> LoopState:
    setup = RunSetup(
        run_id='s0',
        skills=(ALPHA, BETA),
        examples=(TRAIN, VALIDATION),
        options=LoopOptions(batch_size=5),
    )
    return start_loop(setup).with_judging_planned()


@pytest.fixture
def proposing(judging: LoopState) -> LoopState:
    packet_id = judging.pending_judge_records[0].packet_id
    verdicts = {'r1': frozenset[str](), 'r2': frozenset({'beta'})}
    return judging.with_answers(packet_id, verdicts).with_proposal_assigned()


class TestVerdictsFromAnswer:
    rows = st.lists(st.frozensets(st.text(max_size=12)), min_size=1, max_size=12)

    def answer_for(self, rows: Rows) -> JudgeAnswer:
        return {f'q{index}': sorted(row) for index, row in enumerate(rows, start=1)}

    def record_for(self, rows: Rows) -> JudgeRecord:
        request_ids = tuple(f'r{number}' for number, _ in enumerate(rows))
        return JudgeRecord(packet_id='j1', request_ids=request_ids, skill_order=())

    @given(rows=rows)
    def test_encoded_verdicts_round_trip(self, rows: Rows) -> None:
        encoded = msgspec.json.encode(self.answer_for(rows))

        assert verdicts_from_answer(self.record_for(rows), encoded) == tuple(rows)

    @given(rows=rows, data=st.data())
    def test_broken_json_is_a_malformed_answer(self, rows: Rows, data: st.DataObject) -> None:
        broken = data.draw(broken_json(self.answer_for(rows)))

        with pytest.raises(MalformedAnswerError):
            verdicts_from_answer(self.record_for(rows), broken)


class TestPackets:
    def test_a_judge_packet_shows_when_to_use_below_the_description(
        self, judging: LoopState
    ) -> None:
        (packet,) = judge_packets(judging)

        assert packet.skills == {
            'alpha': 'Use for alpha work.\nWhen the user mentions alpha.',
            'beta': 'Use for beta work.',
        }

    def test_a_propose_packet_shows_what_the_weakest_skill_missed(
        self, proposing: LoopState
    ) -> None:
        packet = propose_packet(proposing, ())

        assert packet is not None
        assert (packet.skill, packet.missed) == ('alpha', ('alpha please',))
        assert packet.when_to_use == ALPHA.when_to_use
