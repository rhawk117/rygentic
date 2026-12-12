"""One evaluation in progress: the verdicts so far and the packets still out."""

from typing import TYPE_CHECKING, Self

import msgspec
from msgspec.structs import replace

from rygentic_skilltool.tune.domain.values import Evaluation, JudgeRecord

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


class Judging(msgspec.Struct, frozen=True, kw_only=True):
    evaluation: Evaluation
    pending: tuple[JudgeRecord, ...] = ()

    @property
    def judged_ids(self) -> frozenset[str]:
        return frozenset(self.evaluation.verdicts)

    @property
    def assigned_ids(self) -> frozenset[str]:
        pending = (request_id for record in self.pending for request_id in record.request_ids)
        return self.judged_ids | frozenset(pending)

    def record(self, packet_id: str) -> JudgeRecord | None:
        matching = (record for record in self.pending if record.packet_id == packet_id)
        return next(matching, None)

    def with_records(self, records: Sequence[JudgeRecord]) -> Self:
        return replace(self, pending=(*self.pending, *records))

    def with_answers(self, answered: Mapping[str, frozenset[str]]) -> Self:
        evaluation = replace(
            self.evaluation,
            verdicts={**self.evaluation.verdicts, **answered},
        )
        shrunk = [record.without(answered) for record in self.pending]
        pending = tuple(record for record in shrunk if record.request_ids)
        return replace(self, evaluation=evaluation, pending=pending)

    def is_complete(self, total: int) -> bool:
        return len(self.evaluation.verdicts) == total
