"""What a tuning run starts from: the skills, the labeled requests and the options."""

from itertools import batched
from typing import TYPE_CHECKING

import msgspec

from rygentic_skilltool.tune.domain.sampling import SeededOrder
from rygentic_skilltool.tune.domain.values import JudgeRecord, LoopOptions, Skill, TriggerExample

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


class RunSetup(msgspec.Struct, frozen=True, kw_only=True):
    run_id: str
    skills: tuple[Skill, ...]
    examples: tuple[TriggerExample, ...]
    options: LoopOptions

    @property
    def skill_names(self) -> frozenset[str]:
        return frozenset(skill.name for skill in self.skills)

    @property
    def skills_by_name(self) -> dict[str, Skill]:
        return {skill.name: skill for skill in self.skills}

    @property
    def original_descriptions(self) -> dict[str, str]:
        return {skill.name: skill.description for skill in self.skills}

    @property
    def requests_by_id(self) -> dict[str, str]:
        return {example.request_id: example.request for example in self.examples}

    def requests_for(self, record: JudgeRecord) -> dict[str, str]:
        requests = self.requests_by_id
        return {request_id: requests[request_id] for request_id in record.request_ids}

    def packet_id(self, kind: str, number: int) -> str:
        return f'{kind}{number}-{self.run_id}'

    def plan_record(self, number: int, batch: tuple[str, ...]) -> JudgeRecord:
        order = SeededOrder(seed=self.options.seed, label=f'judge{number}')
        return JudgeRecord(
            packet_id=self.packet_id('j', number),
            request_ids=batch,
            skill_order=order.arrange(self.skill_names),
        )

    def plan_records(self, first: int, request_ids: Sequence[str]) -> tuple[JudgeRecord, ...]:
        order = SeededOrder(seed=self.options.seed, label=f'batch{first}')
        batches = batched(order.arrange(request_ids), self.options.batch_size, strict=False)
        numbered = enumerate(batches, start=first)
        return tuple(self.plan_record(number, batch) for number, batch in numbered)

    def changed(self, descriptions: Mapping[str, str]) -> tuple[Skill, ...]:
        return tuple(
            skill for skill in self.skills if descriptions[skill.name] != skill.description
        )
