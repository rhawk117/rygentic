from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from rygentic_skilltool.tune.domain.scoring import Scorecard
from rygentic_skilltool.tune.domain.values import JudgeRecord, LoopOptions, RoutingOptions
from rygentic_skilltool.tune.policy import (
    AnswerPolicy,
    LoopOptionsPolicy,
    Proposal,
    ProposalPolicy,
    RoundPolicy,
)

from packages.skilltool.tests.unit.tune.strategies import (
    UNKNOWN_SKILLS,
    answer_keys,
    wrong_answer_keys,
)

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


def create_answer_policy(size: int) -> AnswerPolicy:
    request_ids = tuple(f'r{number}' for number in range(size))
    record = JudgeRecord(packet_id='j1', request_ids=request_ids, skill_order=('a', 'b'))
    return AnswerPolicy(record=record)


class TestAnswerKeys:
    sizes = st.integers(min_value=1, max_value=20)

    @given(size=sizes, data=st.data())
    def test_wrong_keys_are_refused(self, size: int, data: st.DataObject) -> None:
        keys = data.draw(wrong_answer_keys(size))

        problem = create_answer_policy(size).get_answer_keys_problem(keys)

        assert problem is not None
        assert 'keys' in problem.reason

    @given(size=sizes)
    def test_exact_keys_have_no_problem(self, size: int) -> None:
        assert create_answer_policy(size).get_answer_keys_problem(answer_keys(size)) is None


class TestVerdicts:
    policy = create_answer_policy(2)
    known = st.frozensets(st.sampled_from(('a', 'b')))

    @given(verdicts=st.lists(known, max_size=1) | st.lists(known, min_size=3, max_size=6))
    def test_a_wrong_number_of_verdicts_is_refused(self, verdicts: list[frozenset[str]]) -> None:
        problem = self.policy.get_verdicts_problem(verdicts)

        assert problem is not None
        assert 'expected 2' in problem.reason

    @given(before=known, after=known, stray=st.sampled_from(UNKNOWN_SKILLS))
    def test_an_unknown_skill_is_refused(
        self, before: frozenset[str], after: frozenset[str], stray: str
    ) -> None:
        problem = self.policy.get_verdicts_problem([before, after | {stray}])

        assert problem is not None
        assert repr(stray) in problem.reason

    @given(verdicts=st.lists(known, min_size=2, max_size=2))
    def test_known_skills_have_no_problem(self, verdicts: list[frozenset[str]]) -> None:
        assert self.policy.get_verdicts_problem(verdicts) is None


class TestProposal:
    when_to_use = 'Use this skill when the request mentions x.'
    descriptions = st.from_regex(r'Use for [a-z ]{1,40}\.', fullmatch=True)

    def find_reason(
        self, text: str, *, rejected: tuple[str, ...] = (), listing_limit: int = 1536
    ) -> str | None:
        proposal = Proposal(
            description=text, current='Old.', when_to_use=self.when_to_use, rejected=rejected
        )
        options = LoopOptions(max_listing_chars=listing_limit)
        problem = ProposalPolicy(proposal=proposal, options=options).get_proposal_problem()
        return problem.reason if problem else None

    @given(text=descriptions)
    def test_plain_new_text_has_no_problem(self, text: str) -> None:
        assert self.find_reason(text) is None

    @given(text=st.text(min_size=1, max_size=60))
    def test_rejected_text_is_never_accepted_again(self, text: str) -> None:
        assert self.find_reason(text, rejected=(text.strip(),)) is not None

    @given(before=descriptions, after=descriptions, character=st.sampled_from('<>\x00\x1b'))
    def test_characters_a_listing_cannot_show_are_refused(
        self, before: str, after: str, character: str
    ) -> None:
        reason = self.find_reason(f'{before}{character}{after}')

        assert reason is not None
        assert 'not allowed' in reason

    @given(text=descriptions)
    def test_the_listing_limit_counts_when_to_use(self, text: str) -> None:
        length = len(text) + len(self.when_to_use)

        assert self.find_reason(text, listing_limit=length) is None
        assert 'listing limit' in str(self.find_reason(text, listing_limit=length - 1))


@dataclass(slots=True, kw_only=True, frozen=True)
class PlayedRound:
    name: str
    current: Scorecard
    challenger: Scorecard
    won: bool
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def played_round_cases() -> pytest.MarkDecorator:
    current = Scorecard(train=0.5, validation=0.5)
    gain = PlayedRound(
        name='validation-gain',
        current=current,
        challenger=Scorecard(train=0.4, validation=0.6),
        won=True,
    )
    loss = PlayedRound(
        name='validation-loss',
        current=current,
        challenger=Scorecard(train=0.9, validation=0.4),
        won=False,
    )
    tie_break = PlayedRound(
        name='tie-broken-by-train',
        current=current,
        challenger=Scorecard(train=0.6, validation=0.5),
        won=True,
    )
    unchanged = PlayedRound(name='no-change', current=current, challenger=current, won=False)
    return pytest.mark.parametrize(
        'played', [gain.param, loss.param, tie_break.param, unchanged.param]
    )


class TestRound:
    unit = st.floats(min_value=0.0, max_value=1.0)
    scorecards = st.builds(Scorecard, train=unit, validation=unit)
    gain_options = st.builds(LoopOptions, min_gain=st.floats(min_value=0.0, max_value=0.5))

    def is_won(
        self, current: Scorecard, challenger: Scorecard, options: LoopOptions | None = None
    ) -> bool:
        options = options or LoopOptions()
        return RoundPolicy(current=current, challenger=challenger, options=options).is_won

    @played_round_cases()
    def test_acceptance_rule(self, played: PlayedRound) -> None:
        assert self.is_won(played.current, played.challenger) is played.won

    @given(current=scorecards, winner=scorecards, other=scorecards, options=gain_options)
    def test_a_challenger_at_least_as_good_as_a_winner_also_wins(
        self, current: Scorecard, winner: Scorecard, other: Scorecard, options: LoopOptions
    ) -> None:
        assume(self.is_won(current, winner, options))
        dominating = Scorecard(
            train=max(winner.train, other.train),
            validation=max(winner.validation, other.validation),
        )

        assert self.is_won(current, dominating, options)

    @given(current=scorecards, challenger=scorecards, options=gain_options)
    def test_lower_validation_never_wins(
        self, current: Scorecard, challenger: Scorecard, options: LoopOptions
    ) -> None:
        assume(challenger.validation < current.validation)

        assert not self.is_won(current, challenger, options)


@dataclass(slots=True, kw_only=True, frozen=True)
class DegenerateOptions:
    name: str
    options: LoopOptions
    flag: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def degenerate_options_cases() -> pytest.MarkDecorator:
    no_workers = RoutingOptions(concurrency=0)
    no_time = RoutingOptions(timeout_seconds=0)
    cases = (
        ('no-batch', LoopOptions(batch_size=0), '--batch-size'),
        ('no-rounds', LoopOptions(max_rounds=0), '--max-rounds'),
        ('no-patience', LoopOptions(patience=0), '--patience'),
        ('all-held-out', LoopOptions(validation_fraction=1.0), '--validation-fraction'),
        ('none-held-out', LoopOptions(validation_fraction=0.0), '--validation-fraction'),
        ('no-workers', LoopOptions(routing=no_workers), '--concurrency'),
        ('no-time', LoopOptions(routing=no_time), '--timeout'),
    )
    params = tuple(
        DegenerateOptions(name=name, options=options, flag=flag).param
        for name, options, flag in cases
    )
    return pytest.mark.parametrize('degenerate', params)


class TestLoopOptions:
    @degenerate_options_cases()
    def test_degenerate_options_name_their_flag(self, degenerate: DegenerateOptions) -> None:
        problem = LoopOptionsPolicy(options=degenerate.options).get_options_problem()

        assert problem is not None
        assert degenerate.flag in problem.reason

    def test_the_defaults_have_no_problem(self) -> None:
        assert LoopOptionsPolicy(options=LoopOptions()).get_options_problem() is None
