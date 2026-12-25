from datetime import timedelta
from functools import reduce
from operator import getitem
from pathlib import PurePath
from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_usagetool.ingest.transcript import AgentMeta, Subagent, TranscriptReader

from packages.usagetool.tests.records import REPOSITORY
from packages.usagetool.tests.transcripts import (
    build_hook,
    build_prompt,
    build_reply,
    build_tool_result,
    build_tool_use,
    encode_lines,
)
from packages.usagetool.tests.unit.ingest.parser_inputs import (
    ORIGIN,
    READER,
    PrefixLocator,
    folder_names,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import FactBatch

    from packages.usagetool.tests.transcripts import TranscriptRow

COST = {'type': 'cost-state', 'totalCostUSD': 1.5, 'totalLinesAdded': 4}
PULL_REQUEST = 'https://github.com/o/r/pull/1'
UNDECLARED_PATHS = (
    ('prompt', 'isMeta'),
    ('prompt', 'sessionId'),
    ('prompt', 'agentId'),
    ('use', 'agentId'),
    ('use', 'attributionMcpServer'),
    ('use', 'newField'),
    ('result', 'toolUseResult', 'gitOperation', 'commit'),
    ('result', 'toolUseResult', 'gitOperation', 'branch'),
    ('result', 'toolUseResult', 'gitOperation', 'pr', 'action'),
    ('hook', 'attachment', 'exitCode'),
    ('link', 'prRepository'),
)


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

    @pytest.mark.regression
    @given(original=folder_names.map('/srv/{}'.format))
    @example(original='/srv/other').via('calls were located in the original folder of a worktree')
    def test_call_paths_are_relative_to_the_folder_of_the_first_cwd(self, original: str) -> None:
        state = {'type': 'worktree-state', 'worktreeSession': {'originalCwd': original}}
        use = build_tool_use('Read', {'file_path': f'{REPOSITORY}/src/a.py'})

        batch = read_session(READER, state, use)

        (session,) = batch.sessions
        assert session.repository == REPOSITORY
        (call,) = batch.calls
        assert call.file_path == 'src/a.py'

    def test_no_record_holds_text(self, reader: TranscriptReader) -> None:
        use = build_tool_use('Bash', {'command': 'curl sk-secret'})

        batch = read_session(reader, build_prompt('p1', 'sk-secret'), use, build_reply('m2'))

        records = [*batch.sessions, *batch.turns, *batch.responses, *batch.calls]
        assert b'sk-secret' not in msgspec.json.encode(records)


def build_named_rows() -> dict[str, TranscriptRow]:
    operation = {'push': {'branch': 'main'}, 'pr': {'url': PULL_REQUEST}}
    return {
        'prompt': build_prompt('p1'),
        'use': build_tool_use('Bash', {'command': 'ls'}),
        'result': build_tool_result(toolUseResult={'gitOperation': operation}),
        'hook': build_hook('hook_success'),
        'link': {'type': 'pr-link', 'prNumber': 2, 'timestamp': '2026-03-02T12:00:05Z'},
    }


def nest_values(values: st.SearchStrategy[object]) -> st.SearchStrategy[object]:
    return st.lists(values) | st.dictionaries(st.text(), values)


class TestUndeclaredFields:
    integers = st.integers(min_value=-(2**63), max_value=2**63 - 1)
    scalars = st.none() | st.booleans() | integers | st.floats(allow_nan=False) | st.text()
    json_values = st.recursive(scalars, nest_values, max_leaves=5)
    added_fields = st.dictionaries(st.sampled_from(UNDECLARED_PATHS), json_values, min_size=1)

    @pytest.mark.regression
    @given(added=added_fields)
    @example(added={('prompt', 'isMeta'): 'yes'}).via('a field nothing reads skipped the row')
    @example(added={('result', 'toolUseResult', 'gitOperation', 'commit'): {'sha': 5}}).via(
        'a field nothing reads dropped the push beside it'
    )
    def test_an_undeclared_field_changes_no_record(
        self, added: dict[tuple[str, ...], object]
    ) -> None:
        rows = build_named_rows()
        expected = read_session(READER, *rows.values())
        for (*parents, name), value in added.items():
            reduce(getitem, parents, rows)[name] = value

        assert read_session(READER, *rows.values()) == expected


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
