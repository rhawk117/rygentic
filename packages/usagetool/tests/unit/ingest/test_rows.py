from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_usagetool.ingest.rows import (
    IGNORED_TYPES,
    ROW_DECODERS,
    AssistantRow,
    AttachmentRow,
    CostStateRow,
    PullRequestRow,
    RowReader,
    SystemRow,
    TitleRow,
    UserRow,
    WorktreeStateRow,
    join_text,
)

from packages.usagetool.tests.records import STARTED_AT
from packages.usagetool.tests.unit.ingest.parser_inputs import is_within

if TYPE_CHECKING:
    from collections.abc import Iterator

    from _pytest.mark import ParameterSet
    from rygentic_usagetool.ingest.rows import Row

USER = {
    'type': 'user',
    'uuid': 'u1',
    'timestamp': '2026-03-02T12:00:00.000Z',
    'cwd': '/work/app',
    'gitBranch': 'main',
    'version': '2.1.358',
    'sessionId': 's1',
    'entrypoint': 'cli',
    'isVirtual': False,
    'isMeta': False,
    'isCompactSummary': False,
    'agentId': 'a1',
    'promptId': 'p1',
    'turnOrigin': 'human',
    'origin': {'kind': 'human'},
    'toolDenialKind': 'user-rejected',
    'interruptedMessageId': 'm1',
    'toolUseResult': {'gitOperation': {'push': {'branch': 'main'}}},
    'message': {'content': 'hello'},
}
REQUIRED_KEYS = ('type', 'uuid', 'timestamp')
OPTIONAL_KEYS = tuple(key for key in USER if key not in REQUIRED_KEYS)


def encode_line(row: object) -> bytes:
    return msgspec.json.encode(row) + b'\n'


def read_one(row: object) -> Row | None:
    return RowReader().read_line(encode_line(row))


def row_type_cases() -> pytest.MarkDecorator:
    expected = (
        ('user', UserRow),
        ('assistant', AssistantRow),
        ('system', SystemRow),
        ('attachment', AttachmentRow),
        ('cost-state', CostStateRow),
        ('pr-link', PullRequestRow),
        ('custom-title', TitleRow),
        ('ai-title', TitleRow),
        ('worktree-state', WorktreeStateRow),
    )
    return pytest.mark.parametrize(
        ('row_type', 'row_class'),
        [pytest.param(row_type, row_class, id=row_type) for row_type, row_class in expected],
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class UnreadableLine:
    name: str
    line: bytes
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def unreadable_line_cases() -> pytest.MarkDecorator:
    lines = (
        UnreadableLine(name='cut-off', line=b'{"type":"user","uuid":'),
        UnreadableLine(name='blank', line=b'\n'),
        UnreadableLine(name='not-an-object', line=b'[1]\n'),
        UnreadableLine(name='no-type', line=b'{"uuid":"u1"}\n'),
        UnreadableLine(name='not-utf-8', line=b'{"type":"ai-title","aiTitle":"\xff"}\n'),
        UnreadableLine(name='no-uuid', line=b'{"type":"user","timestamp":"2026-03-02T12:00:00Z"}'),
    )
    return pytest.mark.parametrize('unreadable', [line.param for line in lines])


class CountedLines:
    def __init__(self, lines: tuple[bytes, ...]) -> None:
        self.lines = lines
        self.pulled = 0

    def __iter__(self) -> Iterator[bytes]:
        for line in self.lines:
            self.pulled += 1
            yield line


def is_unknown_type(name: str) -> bool:
    return name not in IGNORED_TYPES and name not in ROW_DECODERS


@pytest.fixture
def reader() -> RowReader:
    return RowReader()


@pytest.fixture
def counted_lines() -> CountedLines:
    return CountedLines((encode_line(USER), encode_line(USER)))


class TestRowReader:
    unknown_names = st.text(min_size=1).filter(is_unknown_type)
    timed_types = ('user', 'assistant', 'system', 'attachment', 'pr-link')

    def assert_left_out(self, line: bytes, *, skipped: int, unknown: dict[str, int]) -> None:
        reader = RowReader()

        assert list(reader.read_rows((line,))) == []
        assert (reader.rows, reader.skipped_rows) == (1, skipped)
        assert reader.unknown_types == unknown

    @row_type_cases()
    def test_row_with_only_its_required_fields_is_read(
        self, row_type: str, row_class: type
    ) -> None:
        row = {key: USER[key] for key in REQUIRED_KEYS} | {'type': row_type}

        assert type(read_one(row)) is row_class

    @given(keys=st.sets(st.sampled_from(OPTIONAL_KEYS)))
    def test_missing_fields_keep_a_row_readable(self, keys: set[str]) -> None:
        row = {key: value for key, value in USER.items() if key not in keys}

        assert isinstance(read_one(row), UserRow)

    @given(keys=st.sets(st.sampled_from(OPTIONAL_KEYS)))
    def test_null_fields_keep_a_row_readable(self, keys: set[str]) -> None:
        assert isinstance(read_one(USER | dict.fromkeys(keys)), UserRow)

    @unreadable_line_cases()
    def test_line_that_does_not_decode_is_skipped(self, unreadable: UnreadableLine) -> None:
        self.assert_left_out(unreadable.line, skipped=1, unknown={})

    @pytest.mark.regression
    @given(row_type=unknown_names)
    @example(row_type='a' * 257).via('a name one over its limit was counted as it came')
    def test_unknown_type_is_counted_by_a_bounded_name(self, row_type: str) -> None:
        counted = row_type if is_within(row_type, 256) else 'unknown'

        self.assert_left_out(encode_line({'type': row_type}), skipped=0, unknown={counted: 1})

    @pytest.mark.regression
    @given(row_type=st.sampled_from(timed_types), moment=st.datetimes(timezones=st.none()))
    @example(row_type='user', moment=STARTED_AT.replace(tzinfo=None)).via(
        'a time without a zone failed the whole transcript'
    )
    def test_row_with_a_time_without_a_zone_is_skipped(
        self, row_type: str, moment: datetime
    ) -> None:
        row = {'type': row_type, 'uuid': 'u1', 'timestamp': moment.isoformat()}

        self.assert_left_out(encode_line(row), skipped=1, unknown={})

    @given(row_type=st.sampled_from(sorted(IGNORED_TYPES)))
    def test_ignored_type_is_not_decoded_or_counted(self, row_type: str) -> None:
        row = {'type': row_type, 'uuid': 5, 'message': 'x' * 10_000}

        self.assert_left_out(encode_line(row), skipped=0, unknown={})

    @pytest.mark.parametrize(
        'row_type',
        [
            pytest.param('frame-link', id='frame-link'),
            pytest.param('artifact-comment-monitor', id='artifact-comment-monitor'),
        ],
    )
    def test_row_seen_in_real_transcripts_is_ignored(self, row_type: str) -> None:
        self.assert_left_out(encode_line({'type': row_type}), skipped=0, unknown={})

    def test_lines_are_pulled_one_at_a_time(
        self, reader: RowReader, counted_lines: CountedLines
    ) -> None:
        rows = reader.read_rows(counted_lines)
        next(rows)

        assert counted_lines.pulled == 1


class TestRowFields:
    def test_listed_fields_are_read_under_their_transcript_names(self) -> None:
        row = read_one(USER)

        assert isinstance(row, UserRow)
        assert (row.session_id, row.git_branch, row.prompt_id) == ('s1', 'main', 'p1')
        assert row.timestamp == datetime(2026, 3, 2, 12, tzinfo=UTC)
        assert row.git_operation
        assert row.git_operation.push
        assert row.git_operation.push.branch == 'main'

    @pytest.mark.parametrize(
        'result',
        [
            pytest.param('Error: no', id='text'),
            pytest.param([{'type': 'text'}], id='list'),
            pytest.param({'gitOperation': 'odd'}, id='unexpected-shape'),
        ],
    )
    def test_other_tool_results_have_no_git_operation(self, result: object) -> None:
        row = read_one(USER | {'toolUseResult': result})

        assert isinstance(row, UserRow)
        assert row.git_operation is None

    def test_text_of_a_block_list_leaves_out_other_blocks(self) -> None:
        content = [{'type': 'text', 'text': 'a'}, {'type': 'image'}, {'type': 'text', 'text': 'b'}]
        row = read_one(USER | {'message': {'content': content}})

        assert isinstance(row, UserRow)
        assert row.message
        assert join_text(row.message.content) == 'ab'
