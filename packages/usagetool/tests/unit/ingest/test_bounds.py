from dataclasses import dataclass
from pathlib import PurePath
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.ingest.transcript import (
    AgentMeta,
    Subagent,
    TranscriptOrigin,
    TranscriptReader,
)

from packages.usagetool.tests.records import REPOSITORY, STARTED_AT
from packages.usagetool.tests.transcripts import (
    build_hook,
    build_prompt,
    build_reply,
    build_system,
    build_tool_result,
    build_tool_use,
    encode_lines,
    stamp,
)

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

    from packages.usagetool.tests.transcripts import TranscriptRow

MARKER = 'sk-marker'
CONTROLLED = f'{MARKER}\n'
OVERLONG = MARKER + 'x' * 1100
ORIGIN = TranscriptOrigin(
    source_id='/config/s1.jsonl',
    session_id='s1',
    fingerprint='1:1',
    parser_version=1,
    read_at=STARTED_AT,
)


@dataclass(slots=True, kw_only=True, frozen=True)
class SameLocator:
    def locate(self, cwd: str) -> str:
        return cwd


@dataclass(slots=True, kw_only=True, frozen=True)
class Placement:
    name: str
    rows: tuple[TranscriptRow, ...]

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name)


def place(name: str, *rows: TranscriptRow) -> Placement:
    return Placement(name=name, rows=rows)


def place_strings(value: str) -> tuple[Placement, ...]:
    state = {'type': 'worktree-state', 'worktreeSession': {'originalCwd': value}}
    link = {'type': 'pr-link', 'prUrl': value, 'timestamp': stamp(3)}
    message = {'id': 'm1', 'model': value, 'content': []}
    operation = {'push': {'branch': value}, 'pr': {'url': value}}
    interruption = build_prompt('p1', '[Request interrupted', uuid=value)
    file_input = {'file_path': f'{REPOSITORY}/{value}'}
    return (
        place('cwd', build_prompt('p1', cwd=value)),
        place('original-cwd', state, build_prompt('p1', cwd=None)),
        place('branch', build_prompt('p1', gitBranch=value)),
        place('version', build_prompt('p1', version=value)),
        place('entrypoint', build_prompt('p1', entrypoint=value)),
        place('prompt-id', build_prompt(value), build_tool_use('Read', {}), build_reply()),
        place('entry-uuid', build_tool_use('Read', {}, uuid=value), interruption),
        place('agent-id', build_tool_use('Read', {}, agentId=value)),
        place('tool-name', build_tool_use(value, {})),
        place('call-id', build_tool_use('Read', {}, call_id=value)),
        place('file-path', build_tool_use('Read', file_input)),
        place('skill', build_tool_use('Skill', {'skill': value})),
        place('attribution-skill', build_tool_use('Read', {}, attributionSkill=value)),
        place('attribution-plugin', build_tool_use('Read', {}, attributionPlugin=value)),
        place('denial', build_tool_use('Read', {}), build_tool_result(toolDenialKind=value)),
        place('response-id', build_reply(value)),
        place('model', build_reply() | {'message': message}),
        place('effort', build_reply(effort=value)),
        place('hook-event', build_hook('hook_success', hookEvent=value)),
        place('hook-name', build_hook('hook_success', hookName=value)),
        place('trigger', build_system('compact_boundary', compactMetadata={'trigger': value})),
        place('git-operation', build_tool_result(toolUseResult={'gitOperation': operation})),
        place('pr-link', link),
    )


def marked_transcript_cases() -> pytest.MarkDecorator:
    long_program = build_tool_use('Bash', {'command': MARKER + 'x' * 100})
    placements = [
        *(place(f'control-{each.name}', *each.rows) for each in place_strings(CONTROLLED)),
        *(place(f'long-{each.name}', *each.rows) for each in place_strings(OVERLONG)),
        place('long-program', long_program),
    ]
    return pytest.mark.parametrize('placement', [placement.param for placement in placements])


@pytest.fixture
def reader() -> TranscriptReader:
    return TranscriptReader(locator=SameLocator(), temp_folders=(PurePath('/scratch'),))


class TestKeptStrings:
    @marked_transcript_cases()
    def test_an_unbounded_string_never_reaches_the_batch(
        self, reader: TranscriptReader, placement: Placement
    ) -> None:
        batch = reader.read_session(encode_lines(*placement.rows), ORIGIN)

        assert batch.source.skipped_rows == 0
        assert MARKER.encode() not in msgspec.json.encode(batch)

    @pytest.mark.parametrize(
        'value', [pytest.param(CONTROLLED, id='control'), pytest.param(OVERLONG, id='long')]
    )
    def test_meta_strings_are_bounded(self, reader: TranscriptReader, value: str) -> None:
        meta = AgentMeta(agent_type=value, model=value, parent_agent_id=value)
        subagent = Subagent(agent_id='g1', meta=meta)

        batch = reader.read_subagent(encode_lines(build_prompt('p1')), ORIGIN, subagent)

        (agent,) = batch.agents
        assert (agent.agent_type, agent.model, agent.parent_agent_id) == ('unknown', None, None)

    @pytest.mark.parametrize('kind', ['custom', 'ai'])
    def test_a_title_is_cut_and_loses_control_characters(
        self, reader: TranscriptReader, kind: str
    ) -> None:
        title = 'a\tb\n' + 'c' * 300 + MARKER
        row = {'type': f'{kind}-title', f'{kind}Title': title}

        batch = reader.read_session(encode_lines(build_prompt('p1'), row), ORIGIN)

        (session,) = batch.sessions
        assert session.title == 'a b ' + 'c' * 252

    def test_a_fork_context_row_is_ignored(self, reader: TranscriptReader) -> None:
        lines = encode_lines({'type': 'fork-context-ref'})

        assert reader.read_session(lines, ORIGIN).unknown_types == {}
