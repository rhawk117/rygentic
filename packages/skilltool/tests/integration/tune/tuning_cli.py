"""Drives `tune` from the command line the way a host agent does."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
from rygentic_skilltool.main import main
from rygentic_skilltool.tune.schemas import JudgePacket, JudgeWork, ProposePacket
from rygentic_skilltool.tune.store import JsonLoopStore
from rygentic_skilltool.tune.wiring import STATE_CODEC

if TYPE_CHECKING:
    import pytest
    from rygentic_skilltool.tune.domain.state import LoopState
    from rygentic_skilltool.tune.domain.values import Judge

    from packages.skilltool.tests.agent import ScriptedAgent
    from packages.skilltool.tests.integration.tune.library_files import LibraryFiles


class WorkKind(msgspec.Struct, frozen=True, kw_only=True):
    kind: str


@dataclass(slots=True, kw_only=True, frozen=True)
class CommandResult:
    exit_code: int
    output: str
    problem: str


@dataclass(slots=True, kw_only=True, frozen=True)
class TuningCli:
    workdir: Path
    library: LibraryFiles
    capsys: pytest.CaptureFixture[str]

    @property
    def state_file(self) -> Path:
        return self.workdir.joinpath('state.json')

    def start(self, *arguments: str) -> int:
        return main(['tune', '--state', str(self.state_file), *arguments])

    def run(self, *arguments: str) -> CommandResult:
        self.capsys.readouterr()
        exit_code = self.start(*arguments)
        captured = self.capsys.readouterr()
        return CommandResult(exit_code=exit_code, output=captured.out, problem=captured.err)

    def init(self, judge: Judge, *options: str) -> CommandResult:
        skills = ('--skills', str(self.library.skills_dir))
        triggers = ('--triggers', str(self.library.triggers_file))
        return self.run('init', *skills, *triggers, '--judge', judge, *options)

    def output(self, *arguments: str) -> str:
        result = self.run(*arguments)
        assert (result.exit_code, result.problem) == (0, '')
        return result.output

    def decoded[T](self, shape: type[T], *arguments: str) -> T:
        return msgspec.json.decode(self.output(*arguments), type=shape)

    def submission(self, packet_id: str, answer: object) -> tuple[str, ...]:
        path = self.workdir.joinpath(f'answer-{packet_id}.json')
        path.write_bytes(msgspec.json.encode(answer))
        return ('submit', '--packet', packet_id, '--answer', str(path))

    def judge_packets(self) -> list[JudgePacket]:
        published = self.decoded(JudgeWork, 'next').packets
        files = [Path(entry.path).read_bytes() for entry in published]
        return [msgspec.json.decode(data, type=JudgePacket) for data in files]

    def saved_state(self) -> LoopState:
        return JsonLoopStore(path=self.state_file, codec=STATE_CODEC).read()


@dataclass(slots=True, kw_only=True, frozen=True)
class HostAgent:
    cli: TuningCli
    agent: ScriptedAgent
    claude: Path

    def route(self) -> None:
        self.cli.output('route', '--claude', str(self.claude))

    def judge(self) -> None:
        for packet in self.cli.judge_packets():
            answer = self.agent.judge(packet)
            self.cli.output(*self.cli.submission(packet.packet_id, answer))

    def propose(self) -> None:
        packet = self.cli.decoded(ProposePacket, 'next')
        proposal = {'description': self.agent.propose(packet)}
        self.cli.output(*self.cli.submission(packet.packet_id, proposal))

    def step(self) -> str:
        kind = self.cli.decoded(WorkKind, 'next').kind
        steps = {'route': self.route, 'judge': self.judge, 'propose': self.propose}
        if kind in steps:
            steps[kind]()

        return kind

    def finish(self, max_steps: int = 60) -> None:
        kinds = (self.step() for _ in range(max_steps))
        assert 'done' in kinds
