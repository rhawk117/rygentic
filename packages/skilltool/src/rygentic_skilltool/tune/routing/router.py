"""Judges a batch of requests by what Claude Code itself loads for each of them."""

import asyncio
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from rygentic_skilltool.tune.errors import RouterUnavailableError, RoutingFailedError
from rygentic_skilltool.tune.routing.session import SessionRunner
from rygentic_skilltool.tune.routing.staging import StubProject

if TYPE_CHECKING:
    from collections.abc import Mapping

    from rygentic_skilltool.tune.domain.values import RoutingOptions, Skill
    from rygentic_skilltool.tune.routing.transcript import SessionTranscript

DEFAULT_EXECUTABLE = 'claude'


@dataclass(slots=True, kw_only=True, frozen=True)
class RoutedBatch:
    verdicts: Mapping[str, frozenset[str]]
    competitors: frozenset[str] = frozenset()
    failure: RoutingFailedError | None = None


@runtime_checkable
class Router(Protocol):
    async def route(
        self, descriptions: Mapping[str, str], requests: Mapping[str, str]
    ) -> RoutedBatch: ...


@runtime_checkable
class RouterFactory(Protocol):
    def build(self, skills: tuple[Skill, ...], options: RoutingOptions) -> Router: ...


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionBatch:
    project: StubProject
    runner: SessionRunner
    gate: asyncio.Semaphore
    transcripts: dict[str, SessionTranscript] = field(default_factory=dict)
    failures: list[RoutingFailedError] = field(default_factory=list)

    async def run_one(self, request_id: str, request: str) -> None:
        async with self.gate:
            transcript = await self.runner.run(self.project, request)

        self.transcripts[request_id] = transcript

    async def run(self, requests: Mapping[str, str]) -> None:
        try:
            async with asyncio.TaskGroup() as group:
                for request_id, request in requests.items():
                    group.create_task(self.run_one(request_id, request))
        except* RoutingFailedError as failed:
            self.failures.extend(
                failure for failure in failed.exceptions if isinstance(failure, RoutingFailedError)
            )

    def summarize(self) -> RoutedBatch:
        team = self.project.team
        listed = frozenset[str]().union(*(entry.listed for entry in self.transcripts.values()))
        return RoutedBatch(
            verdicts={
                request_id: transcript.loaded_skills(team)
                for request_id, transcript in self.transcripts.items()
            },
            competitors=listed - team,
            failure=next(iter(self.failures), None),
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class ClaudeCodeRouter:
    runner: SessionRunner
    skills: tuple[Skill, ...]

    async def route(
        self, descriptions: Mapping[str, str], requests: Mapping[str, str]
    ) -> RoutedBatch:
        with tempfile.TemporaryDirectory(prefix='skill-routing-') as root:
            project = StubProject(root=Path(root), skills=self.skills)
            project.stage(descriptions)
            gate = asyncio.Semaphore(self.runner.options.concurrency)
            batch = SessionBatch(project=project, runner=self.runner, gate=gate)
            await batch.run(requests)

        return batch.summarize()


@dataclass(slots=True, kw_only=True, frozen=True)
class ClaudeCodeRouterFactory:
    executable: str | None = None

    def build(self, skills: tuple[Skill, ...], options: RoutingOptions) -> Router:
        requested = self.executable or DEFAULT_EXECUTABLE
        resolved = shutil.which(requested)
        if resolved is None:
            raise RouterUnavailableError(executable=requested)

        runner = SessionRunner(executable=resolved, options=options)
        return ClaudeCodeRouter(runner=runner, skills=skills)
