from dataclasses import dataclass
from datetime import timedelta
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
    build_prompt,
    build_reply,
    build_tool_result,
    build_tool_use,
    encode_lines,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import FactBatch

    from packages.usagetool.tests.transcripts import TranscriptRow

ORIGIN = TranscriptOrigin(
    source_id='/config/s1.jsonl',
    session_id='s1',
    fingerprint='1:1',
    parser_version=1,
    read_at=STARTED_AT,
)
COST = {'type': 'cost-state', 'totalCostUSD': 1.5, 'totalLinesAdded': 4}


@dataclass(slots=True, kw_only=True, frozen=True)
class PrefixLocator:
    def locate(self, cwd: str) -> str:
        return REPOSITORY if cwd.startswith(REPOSITORY) else cwd


@pytest.fixture
def reader() -> TranscriptReader:
    return TranscriptReader(locator=PrefixLocator(), temp_folders=(PurePath('/scratch'),))


def read_session(reader: TranscriptReader, *rows: TranscriptRow) -> FactBatch:
    return reader.read_session(encode_lines(*rows), ORIGIN)


class TestReadSession:
    def test_it_gives_the_session_its_turns_and_calls(self, reader: TranscriptReader) -> None:
        cwd = f'{REPOSITORY}/src'
        use = build_tool_use('Read', {'file_path': f'{REPOSITORY}/src/a.py'}, cwd=cwd)

        batch = read_session(
            reader,
            build_prompt('p1', cwd=cwd, gitBranch='main', entrypoint='cli', version='2'),
            use,
            build_tool_result(seconds=9),
            {'type': 'ai-title', 'aiTitle': 'guess'},
            {'type': 'custom-title', 'customTitle': 'mine'},
            {'type': 'ai-title', 'aiTitle': 'newer guess'},
            COST | {'totalCostUSD': 0.5},
            COST,
        )

        (session,) = batch.sessions
        assert (session.repository, session.title, session.branch) == (REPOSITORY, 'mine', 'main')
        assert (session.cost_usd, session.lines_added, session.lines_removed) == (1.5, 4, None)
        assert session.ended_at - session.started_at == timedelta(seconds=9)
        assert (session.entrypoint, session.version, session.is_temporary) == ('cli', '2', False)
        assert [call.file_path for call in batch.calls] == ['src/a.py']
        assert [turn.turn_id for turn in batch.turns] == ['p1']
        assert len(batch.responses) == 1
        assert batch.agents == ()

    def test_it_counts_the_rows_of_the_source(self, reader: TranscriptReader) -> None:
        lines = [*encode_lines(build_prompt('p1'), {'type': 'brand-new'}), b'not json\n']

        batch = reader.read_session(lines, ORIGIN)

        source = batch.source
        assert (source.kind, source.source_id) == ('transcript', ORIGIN.source_id)
        assert (source.rows, source.skipped_rows, source.unknown_types) == (3, 1, 1)
        assert batch.unknown_types == {'brand-new': 1}

    @pytest.mark.parametrize(
        ('cwd', 'is_temporary'),
        [
            pytest.param('/scratch/run', True, id='inside'),
            pytest.param('/scratch', True, id='the-folder'),
            pytest.param('/scratched', False, id='same-prefix'),
        ],
    )
    def test_a_session_under_a_temp_folder_is_temporary(
        self, reader: TranscriptReader, cwd: str, is_temporary: bool
    ) -> None:
        (session,) = read_session(reader, build_prompt('p1', cwd=cwd)).sessions

        assert session.is_temporary is is_temporary

    def test_the_worktree_state_gives_a_missing_cwd(self, reader: TranscriptReader) -> None:
        state = {'type': 'worktree-state', 'worktreeSession': {'originalCwd': REPOSITORY}}

        (session,) = read_session(reader, state, build_prompt('p1', cwd=None)).sessions

        assert session.repository == REPOSITORY

    def test_no_record_holds_text(self, reader: TranscriptReader) -> None:
        use = build_tool_use('Bash', {'command': 'curl sk-secret'})

        batch = read_session(reader, build_prompt('p1', 'sk-secret'), use, build_reply('m2'))

        records = [*batch.sessions, *batch.turns, *batch.responses, *batch.calls]
        assert b'sk-secret' not in msgspec.json.encode(records)


class TestReadSubagent:
    def test_it_gives_an_agent_and_marks_its_facts(self, reader: TranscriptReader) -> None:
        meta = AgentMeta(agent_type='Explore', spawn_depth=2, finished=True)
        lines = encode_lines(
            build_prompt('p1'),
            build_tool_use('Bash', {'command': 'ls'}),
            build_tool_result(seconds=6),
        )

        batch = reader.read_subagent(lines, ORIGIN, Subagent(agent_id='g1', meta=meta))

        (agent,) = batch.agents
        assert (agent.agent_id, agent.agent_type, agent.depth) == ('g1', 'Explore', 2)
        assert agent.ended_at - agent.started_at == timedelta(seconds=6)
        assert (batch.source.kind, batch.sessions, batch.turns) == ('subagent', (), ())
        assert [(call.agent_id, call.turn_id) for call in batch.calls] == [('g1', 'p1')]
        assert [response.agent_id for response in batch.responses] == ['g1']
