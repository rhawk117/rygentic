from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePath
from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_usagetool.ingest.rows import RowReader

from packages.usagetool.tests.unit.ingest.parser_inputs import pair_parsed_rows

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_usagetool.ingest.records import CallRecord
    from rygentic_usagetool.scope import CallStatus, ErrorKind

REPOSITORY = PurePath('/work/app')


def make_use_row(
    name: str = 'Bash', tool_input: object = None, **extra: object
) -> dict[str, object]:
    block = {'type': 'tool_use', 'id': 'c1', 'name': name, 'input': tool_input or {}}
    return {
        'type': 'assistant',
        'uuid': 'a1',
        'timestamp': '2026-03-02T12:00:00.000Z',
        'message': {'content': [block]},
    } | extra


def make_result_row(
    content: object = 'done', *, is_error: bool = False, **extra: object
) -> dict[str, object]:
    block = {'type': 'tool_result', 'tool_use_id': 'c1', 'is_error': is_error, 'content': content}
    return {
        'type': 'user',
        'uuid': 'u1',
        'timestamp': '2026-03-02T12:00:01.500Z',
        'message': {'content': [block]},
    } | extra


def pair_rows(*rows: dict[str, object], agent_id: str | None = None) -> list[CallRecord]:
    parsed = RowReader().read_rows(map(msgspec.json.encode, rows))
    return pair_parsed_rows(parsed, repository=REPOSITORY, agent_id=agent_id)


def pair_one(*rows: dict[str, object], agent_id: str | None = None) -> CallRecord:
    (call,) = pair_rows(*rows, agent_id=agent_id)
    return call


@dataclass(slots=True, kw_only=True, frozen=True)
class Outcome:
    name: str
    status: CallStatus
    tool: str = 'Bash'
    text: str = 'done'
    is_error: bool = False
    denial: str | None = None
    error_kind: ErrorKind | None = None
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def create_failure(name: str, text: str, error_kind: ErrorKind, *, tool: str = 'Bash') -> Outcome:
    return Outcome(
        name=name, status='error', tool=tool, text=text, is_error=True, error_kind=error_kind
    )


def outcome_cases() -> pytest.MarkDecorator:
    outcomes = (
        Outcome(name='ok', status='ok'),
        Outcome(name='rejected', status='denied', is_error=True, denial='user-rejected'),
        Outcome(name='interrupted', status='interrupted', is_error=True, denial='interrupted'),
        create_failure('exit-code', 'Exit code 1\nit timed out', 'command_failed'),
        create_failure('missing', '<tool_use_error>File does not exist.', 'file_missing'),
        create_failure('unread', 'File has not been read yet.', 'file_not_read'),
        create_failure('not-found', 'String to replace not found in file.', 'edit_mismatch'),
        create_failure('matches', 'Found 2 matches of the string to replace', 'edit_mismatch'),
        create_failure('modified', 'File has been modified since read', 'edit_mismatch'),
        create_failure('denied-for', 'Permission denied for tool', 'permission'),
        create_failure('denied', 'Permission for this action was denied', 'permission'),
        create_failure('requested', 'Claude requested permissions to write', 'permission'),
        create_failure('timeout', 'Command timed out', 'timeout'),
        create_failure('executing', 'Error executing tool x', 'mcp'),
        create_failure('mcp-tool', 'File does not exist', 'mcp', tool='mcp__docs__read'),
        create_failure('unmatched', 'boom', 'other'),
    )
    return pytest.mark.parametrize('outcome', [outcome.param for outcome in outcomes])


class TestPairCalls:
    @outcome_cases()
    def test_result_sets_the_status_and_error_kind(self, outcome: Outcome) -> None:
        extra = {'toolDenialKind': outcome.denial}
        result = make_result_row(outcome.text, is_error=outcome.is_error, **extra)

        call = pair_one(make_use_row(outcome.tool), result)

        assert (call.status, call.denial, call.error_kind) == (
            outcome.status,
            outcome.denial,
            outcome.error_kind,
        )

    def test_use_without_a_result_is_unfinished(self) -> None:
        call = pair_one(make_use_row())

        assert (call.status, call.duration_ms, call.result_bytes) == ('unfinished', None, 0)

    def test_result_gives_the_duration_and_size(self) -> None:
        content = [{'type': 'text', 'text': 'é'}, {'type': 'image'}, {'type': 'text', 'text': 'a'}]

        call = pair_one(make_use_row(), make_result_row(content))

        assert (call.duration_ms, call.result_bytes) == (1500, 3)
        assert call.at == datetime(2026, 3, 2, 12, tzinfo=UTC)

    def test_result_before_its_use_time_has_no_duration(self) -> None:
        result = make_result_row(timestamp='2026-03-02T11:59:59Z')

        assert pair_one(make_use_row(), result).duration_ms is None

    def test_call_belongs_to_the_latest_prompt(self) -> None:
        prompt = {'type': 'user', 'uuid': 'u0', 'timestamp': '2026-03-02T12:00:00Z'}
        use = make_use_row(isVirtual=True, attributionSkill='review')

        call = pair_one(
            prompt | {'promptId': 'p1'}, use | {'attributionPlugin': 'cookbook'}, agent_id='g1'
        )

        assert (call.session_id, call.turn_id, call.agent_id, call.entry_uuid) == (
            's1',
            'p1',
            'g1',
            'a1',
        )
        assert (call.skill, call.plugin, call.is_nested) == ('review', 'cookbook', True)

    def test_repeated_use_is_one_call(self) -> None:
        assert len(pair_rows(make_use_row(), make_use_row())) == 1


class TestKeptNames:
    @pytest.mark.parametrize(
        ('tool', 'server'),
        [
            pytest.param('mcp__docs__read', 'docs', id='mcp'),
            pytest.param('mcp__docs', None, id='no-tool-part'),
            pytest.param('Read', None, id='built-in'),
        ],
    )
    def test_mcp_server_comes_from_the_tool_name(self, tool: str, server: str | None) -> None:
        assert pair_one(make_use_row(tool)).mcp_server == server

    def test_command_keeps_its_program_and_no_secret(self) -> None:
        command = 'API_KEY=sk-hunter2 PASSWORD="hunter2 two" /usr/bin/curl -d hunter2'
        use = make_use_row('Bash', {'command': command})

        call = pair_one(use, make_result_row('hunter2'))

        assert call.program == 'curl'
        assert b'hunter2' not in msgspec.json.encode(call)

    @pytest.mark.parametrize(
        ('tool', 'invoked', 'kept'),
        [
            pytest.param('Skill', 'commit', 'commit', id='plain'),
            pytest.param('Skill', 'cookbook:retro_2.0', 'cookbook:retro_2.0', id='plugin'),
            pytest.param('Skill', 'a:b:c', 'review', id='two-colons'),
            pytest.param('Skill', 'hunter2 please', 'review', id='not-a-name'),
            pytest.param('Skill', None, 'review', id='missing'),
            pytest.param('Read', 'commit', 'review', id='other-tool'),
        ],
    )
    def test_skill_is_the_invoked_one_or_the_attributed_one(
        self, tool: str, invoked: str | None, kept: str
    ) -> None:
        use = make_use_row(tool, {'skill': invoked}, attributionSkill='review')

        assert pair_one(use).skill == kept

    def test_only_a_shell_tool_has_a_program(self) -> None:
        assert pair_one(make_use_row('mcp__db__run', {'command': 'hunter2'})).program is None

    @pytest.mark.parametrize(
        ('file_path', 'kept'),
        [
            pytest.param('/work/app/src/a.py', 'src/a.py', id='inside'),
            pytest.param('/home/someone/notes.txt', None, id='outside'),
        ],
    )
    def test_file_is_kept_only_inside_the_repository(
        self, file_path: str, kept: str | None
    ) -> None:
        use = make_use_row('Read', {'file_path': file_path, 'content': 'hunter2'})

        assert pair_one(use).file_path == kept
