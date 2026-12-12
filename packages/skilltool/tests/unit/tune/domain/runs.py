"""Small tuning runs with two skills, for driving the loop state by hand."""

from typing import TYPE_CHECKING

from rygentic_skilltool.tune.domain.setup import RunSetup
from rygentic_skilltool.tune.domain.values import LoopOptions, Skill, Split, TriggerExample

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.state import LoopState

SKILLS = (
    Skill(name='alpha', path='/alpha/SKILL.md', description='Use for alpha work.'),
    Skill(name='beta', path='/beta/SKILL.md', description='Use for beta work.'),
)


def example_number(number: int) -> TriggerExample:
    expected = frozenset({'alpha'}) if number % 2 else frozenset[str]()
    split = Split.TRAIN if number % 3 else Split.VALIDATION
    return TriggerExample(
        request_id=f'r{number}',
        request=f'request {number}',
        expected=expected,
        split=split,
    )


def build_setup(count: int, batch_size: int = 3) -> RunSetup:
    return RunSetup(
        run_id='d0',
        skills=SKILLS,
        examples=tuple(map(example_number, range(count))),
        options=LoopOptions(batch_size=batch_size),
    )


def judge_everything(state: LoopState) -> LoopState:
    judged = state.with_judging_planned()
    for record in judged.pending_judge_records:
        verdicts = [frozenset({'alpha'})] * len(record.request_ids)
        judged = judged.with_verdicts(record.packet_id, verdicts)

    return judged
