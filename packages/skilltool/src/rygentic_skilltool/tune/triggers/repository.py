"""Reads a YAML trigger set and splits it into training and validation requests."""

from dataclasses import dataclass
from itertools import groupby
from operator import attrgetter
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import msgspec
import yaml

from rygentic_skilltool.tune.domain.sampling import SeededOrder
from rygentic_skilltool.tune.domain.values import Split, TriggerExample
from rygentic_skilltool.tune.errors import MalformedTriggerSetError, TruncatedRequestError
from rygentic_skilltool.tune.files import read_utf8

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence
    from pathlib import Path

    from rygentic_skilltool.tune.domain.values import LoopOptions

type TriggerTextProblem = MalformedTriggerSetError | TruncatedRequestError


@runtime_checkable
class TriggerSetReader(Protocol):
    def read(self, path: Path, options: LoopOptions) -> tuple[TriggerExample, ...]: ...


class TriggerEntry(msgspec.Struct, frozen=True, kw_only=True):
    request: str
    skills: tuple[str, ...] = ()

    @property
    def stratum(self) -> tuple[str, ...]:
        return tuple(sorted(self.skills))


@dataclass(slots=True, kw_only=True, frozen=True)
class StratifiedSplitter:
    options: LoopOptions

    def hold_out(self, entries: Iterable[TriggerEntry]) -> tuple[str, ...]:
        order = SeededOrder(seed=self.options.seed, label='split')
        ranked = order.arrange(entry.request for entry in entries)
        return ranked[: round(len(ranked) * self.options.validation_fraction)]

    def assign(self, entries: Sequence[TriggerEntry]) -> tuple[TriggerExample, ...]:
        stratum = attrgetter('stratum')
        strata = groupby(sorted(entries, key=stratum), key=stratum)
        held_out = {request for _, group in strata for request in self.hold_out(group)}
        return tuple(
            TriggerExample(
                request_id=f'r{index:03d}',
                request=entry.request,
                expected=frozenset(entry.skills),
                split=choose_split(entry, held_out),
            )
            for index, entry in enumerate(entries, start=1)
        )


def choose_split(entry: TriggerEntry, held_out: set[str]) -> Split:
    return Split.VALIDATION if entry.request in held_out else Split.TRAIN


def plain_request_nodes(root: yaml.Node | None) -> list[yaml.ScalarNode]:
    if not isinstance(root, yaml.SequenceNode):
        return []

    return [
        value
        for item in root.value
        if isinstance(item, yaml.MappingNode)
        for key, value in item.value
        if key.value == 'request' and isinstance(value, yaml.ScalarNode) and value.style is None
    ]


def ends_before_comment(node: yaml.ScalarNode, lines: Sequence[str]) -> bool:
    mark = node.end_mark
    if mark is None:
        return False

    return '#' in lines[mark.line][mark.column :]


def comment_truncated_requests(root: yaml.Node | None, text: str) -> list[str]:
    lines = text.splitlines()
    nodes = plain_request_nodes(root)
    return [node.value for node in nodes if ends_before_comment(node, lines)]


def get_text_problem(path: Path, text: str) -> TriggerTextProblem | None:
    try:
        root = yaml.compose(text)
    except yaml.YAMLError as problem:
        return MalformedTriggerSetError(path=path, reason=str(problem).splitlines()[0])

    if not (truncated := comment_truncated_requests(root, text)):
        return None

    return TruncatedRequestError(request=truncated[0])


@dataclass(slots=True, kw_only=True, frozen=True)
class YamlTriggerSetReader:
    def read(self, path: Path, options: LoopOptions) -> tuple[TriggerExample, ...]:
        text = read_utf8(path)
        if problem := get_text_problem(path, text):
            raise problem

        try:
            entries = msgspec.yaml.decode(text, type=list[TriggerEntry])
        except msgspec.DecodeError as problem:
            raise MalformedTriggerSetError(path=path, reason=str(problem)) from problem

        return StratifiedSplitter(options=options).assign(entries)
