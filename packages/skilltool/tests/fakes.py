"""In-memory stand-ins for everything a skilltool command reaches outside itself."""

import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING

import anyio
from rygentic_skilltool.tune.errors import RoutingFailedError, StateMissingError
from rygentic_skilltool.tune.routing.router import RoutedBatch
from rygentic_skilltool.tune.store import PacketFile
from rygentic_skilltool.tune.triggers.repository import StratifiedSplitter
from rygentic_skilltool.tune.wiring import STATE_CODEC

if TYPE_CHECKING:
    from collections.abc import Generator, Iterator, Mapping, Sequence

    from rygentic_core.errors import CannotCheckError
    from rygentic_core.findings import Finding
    from rygentic_skilltool.tune.domain.state import LoopState
    from rygentic_skilltool.tune.domain.values import (
        LoopOptions,
        RoutingOptions,
        Skill,
        TriggerExample,
    )
    from rygentic_skilltool.tune.routing.router import Router
    from rygentic_skilltool.tune.schemas import JudgePacket
    from rygentic_skilltool.tune.store import StateSession
    from rygentic_skilltool.tune.triggers.repository import TriggerEntry

STOPWORDS = frozenset({'a', 'an', 'and', 'for', 'i', 'is', 'my', 'the', 'this', 'to', 'use'})
WORD = re.compile(r'[a-z_]+')
MEMORY_LOCATION = Path('memory:state')
BUILTIN_COMPETITORS = frozenset({'code-review', 'debug'})


def words(text: str) -> frozenset[str]:
    return frozenset(WORD.findall(text.lower())) - STOPWORDS


def overlapping_skills(descriptions: Mapping[str, str], request: str) -> list[str]:
    asked = words(request)
    return sorted(name for name, text in descriptions.items() if words(text) & asked)


@dataclass(slots=True, kw_only=True, frozen=True)
class FakeValidator:
    findings: tuple[Finding, ...] = ()
    problem: CannotCheckError | None = None

    async def validate(self, target: Path, *, include_manifest: bool = True) -> list[Finding]:
        assert await anyio.Path(target).is_dir()
        assert include_manifest
        if self.problem:
            raise self.problem

        return list(self.findings)


@dataclass(slots=True, kw_only=True)
class MemoryLoopStore:
    data: bytes | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def path(self) -> Path:
        return MEMORY_LOCATION

    def read(self) -> LoopState:
        return MemoryStateSession(store=self).read()

    @contextmanager
    def transaction(self) -> Generator[StateSession[LoopState]]:
        with self.lock:
            yield MemoryStateSession(store=self)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryStateSession:
    store: MemoryLoopStore

    def exists(self) -> bool:
        return self.store.data is not None

    def read(self) -> LoopState:
        if self.store.data is None:
            raise StateMissingError(path=MEMORY_LOCATION)

        return STATE_CODEC.decode(self.store.data)

    def commit(self, state: LoopState) -> None:
        self.store.data = STATE_CODEC.encode(state)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryPacketPublisher:
    packets: dict[str, JudgePacket] = field(default_factory=dict)

    def publish(self, packets: Sequence[JudgePacket]) -> tuple[PacketFile, ...]:
        self.packets.update({packet.packet_id: packet for packet in packets})
        return tuple(
            PacketFile(packet_id=packet.packet_id, path=f'memory:{packet.packet_id}')
            for packet in packets
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryWrite:
    skill: str
    description: str
    written: dict[str, str]

    def commit(self) -> None:
        self.written[self.skill] = self.description


@dataclass(slots=True, kw_only=True, frozen=True)
class MemorySkillRepository:
    libraries: Mapping[Path, tuple[Skill, ...]]
    written: dict[str, str] = field(default_factory=dict)

    def discover(self, locations: Sequence[Path]) -> tuple[Skill, ...]:
        return tuple(skill for location in locations for skill in self.libraries[location])

    def plan_write(self, skill: Skill, description: str) -> MemoryWrite:
        return MemoryWrite(skill=skill.name, description=description, written=self.written)


@dataclass(slots=True, kw_only=True, frozen=True)
class MemoryTriggerSetReader:
    trigger_sets: Mapping[Path, Sequence[TriggerEntry]]

    def read(self, path: Path, options: LoopOptions) -> tuple[TriggerExample, ...]:
        return StratifiedSplitter(options=options).assign(self.trigger_sets[path])


@dataclass(slots=True, kw_only=True, frozen=True)
class SequentialRunIds:
    numbers: Iterator[int] = field(default_factory=count)

    def new_id(self) -> str:
        return f't{next(self.numbers)}'


@dataclass(slots=True, kw_only=True, frozen=True)
class OverlapRouter:
    fail_on: str | None = None

    def is_failing(self, request: str) -> bool:
        return self.fail_on is not None and self.fail_on in request

    async def route(
        self, descriptions: Mapping[str, str], requests: Mapping[str, str]
    ) -> RoutedBatch:
        failures = (
            RoutingFailedError(request=request, detail='scripted failure')
            for request in requests.values()
            if self.is_failing(request)
        )
        verdicts = {
            request_id: frozenset(overlapping_skills(descriptions, request))
            for request_id, request in requests.items()
            if not self.is_failing(request)
        }
        return RoutedBatch(
            verdicts=verdicts,
            competitors=BUILTIN_COMPETITORS,
            failure=next(failures, None),
        )


@dataclass(slots=True, kw_only=True)
class OverlapRouterFactory:
    fail_on: str | None = None
    built: int = 0

    def build(self, skills: tuple[Skill, ...], options: RoutingOptions) -> Router:
        assert skills
        assert options.concurrency > 0
        self.built += 1
        return OverlapRouter(fail_on=self.fail_on)
