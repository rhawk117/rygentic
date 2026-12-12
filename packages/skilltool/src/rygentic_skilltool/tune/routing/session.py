"""Runs one headless Claude Code session and reads which skills it loaded."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec

from rygentic_skilltool.tune.errors import RoutingFailedError
from rygentic_skilltool.tune.routing.policy import SessionPolicy
from rygentic_skilltool.tune.routing.transcript import SKILL_TOOL, parse_transcript

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.values import RoutingOptions
    from rygentic_skilltool.tune.routing.staging import StubProject
    from rygentic_skilltool.tune.routing.transcript import SessionTranscript

HEADLESS_FLAGS = (
    '-p',
    '--setting-sources',
    'project',
    '--strict-mcp-config',
    '--no-session-persistence',
    '--permission-prompts',
    'none',
    '--max-turns',
    '1',
    '--tools',
    SKILL_TOOL,
    '--output-format',
    'stream-json',
    '--verbose',
)


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionOutput:
    stdout: str
    stderr: str


async def stop_process(process: asyncio.subprocess.Process) -> None:
    if process.returncode is None:
        process.kill()
        await process.wait()


def read_transcript(output: SessionOutput, request: str) -> SessionTranscript:
    try:
        return parse_transcript(output.stdout)
    except msgspec.DecodeError as problem:
        raise RoutingFailedError(
            request=request, detail=f'unreadable output: {problem}'
        ) from problem


@dataclass(slots=True, kw_only=True, frozen=True)
class SessionRunner:
    executable: str
    options: RoutingOptions

    @property
    def command(self) -> tuple[str, ...]:
        command = (self.executable, *HEADLESS_FLAGS)
        if self.options.model is None:
            return command

        return (*command, '--model', self.options.model)

    async def start(self, project: StubProject, request: str) -> asyncio.subprocess.Process:
        try:
            return await asyncio.create_subprocess_exec(
                *self.command,
                cwd=project.root,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as problem:
            raise RoutingFailedError(request=request, detail=str(problem)) from problem

    async def collect(self, process: asyncio.subprocess.Process, request: str) -> SessionOutput:
        try:
            async with asyncio.timeout(self.options.timeout_seconds):
                stdout, stderr = await process.communicate(request.encode())
        except TimeoutError as problem:
            raise RoutingFailedError(request=request, detail='timed out') from problem

        return SessionOutput(
            stdout=stdout.decode(errors='replace'),
            stderr=stderr.decode(errors='replace'),
        )

    async def run(self, project: StubProject, request: str) -> SessionTranscript:
        process = await self.start(project, request)
        try:
            output = await self.collect(process, request)
        finally:
            await stop_process(process)

        transcript = read_transcript(output, request)
        policy = SessionPolicy(
            request=request,
            team=project.team,
            transcript=transcript,
            stderr=output.stderr,
        )
        if problem := policy.get_session_problem():
            raise problem

        return transcript
