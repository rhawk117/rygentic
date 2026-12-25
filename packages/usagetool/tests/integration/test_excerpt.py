from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.analyze.model import EntryReference
from rygentic_usagetool.errors import (
    ArchiveMissingError,
    EntryNotFoundError,
    SessionNotFoundError,
)
from rygentic_usagetool.excerpt import TEXT_LIMIT, read_excerpt
from rygentic_usagetool.ingest.rows import RowReader
from rygentic_usagetool.redact import MASK

from packages.usagetool.tests.transcripts import (
    build_hook,
    build_prompt,
    build_reply,
    build_system,
    build_tool_result,
    build_tool_use,
    write_transcript,
)

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_usagetool.excerpt import Excerpt

SECRET = 'gh' + 'p_' + 'Zq7' * 14
MIXED_BLOCKS = [
    {'type': 'text', 'text': 'first'},
    {'type': 'tool_result', 'tool_use_id': 'c9', 'content': [{'type': 'text', 'text': 'second'}]},
    {'type': 'image'},
]


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    project = tmp_path.joinpath('projects', 'app')
    prompts = [build_prompt('p1', f'go {number}', seconds=number) for number in range(1, 5)]
    write_transcript(
        project.joinpath('s1.jsonl'),
        *prompts,
        build_tool_use('Bash', {'command': f'export TOKEN={SECRET}'}),
        build_system('compact_boundary', seconds=5),
        build_tool_result(seconds=6),
        build_reply(seconds=7),
        build_prompt('p2', 'x' * TEXT_LIMIT + f' {SECRET} the error', seconds=8),
        build_prompt('p3', MIXED_BLOCKS, seconds=9),
    )
    write_transcript(
        project.joinpath('s1', 'subagents', 'agent-g1.jsonl'),
        build_prompt('p1', 'inside the agent', seconds=20),
    )
    write_transcript(
        project.joinpath('s1', 'subagents', 'agent-g2.jsonl'),
        build_prompt('p1', seconds=30),
        build_hook('hook_success', seconds=31),
        build_hook(
            'hook_blocking_error',
            seconds=32,
            blockingError={'blockingError': f'no {SECRET} here', 'command': 'guard.sh'},
        ),
        build_hook('hook_blocking_error', seconds=33, blockingError='plain reason'),
    )
    return tmp_path


@pytest.fixture
def decoded_lines(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    lines: list[bytes] = []
    read_line = RowReader.read_line

    def record_line(reader: RowReader, line: bytes) -> object:
        lines.append(line)
        return read_line(reader, line)

    monkeypatch.setattr(RowReader, 'read_line', record_line)
    return lines


def read_around(config_dir: Path, entry_uuid: str, context: int = 1) -> Excerpt:
    reference = EntryReference(session_id='s1', entry_uuid=entry_uuid)
    return read_excerpt(config_dir, reference, context=context)


def list_uuids(excerpt: Excerpt) -> list[str]:
    return [entry.entry_uuid for entry in excerpt.entries]


class TestReadExcerpt:
    def test_it_gives_the_neighbours_in_file_order(self, config_dir: Path) -> None:
        excerpt = read_around(config_dir, 'user-3')

        assert list_uuids(excerpt) == ['user-2', 'user-3', 'user-4']
        assert [entry.is_target for entry in excerpt.entries] == [False, True, False]
        assert [entry.text for entry in excerpt.entries] == ['go 2', 'go 3', 'go 4']

    def test_there_are_fewer_neighbours_at_the_start(self, config_dir: Path) -> None:
        assert list_uuids(read_around(config_dir, 'user-1', 2)) == ['user-1', 'user-2', 'user-3']

    def test_a_system_entry_is_found_between_dialogue(self, config_dir: Path) -> None:
        excerpt = read_around(config_dir, 'system-5')

        assert list_uuids(excerpt) == ['assistant-1', 'system-5', 'user-6']
        assert [entry.role for entry in excerpt.entries] == ['assistant', 'system', 'user']

    def test_tool_calls_and_results_are_masked_text(self, config_dir: Path) -> None:
        excerpt = read_around(config_dir, 'assistant-1')

        texts = [entry.text for entry in excerpt.entries]
        assert texts == ['go 4', f'Bash\ncommand: export TOKEN={MASK}', 'done']
        assert excerpt.masked == 1

    def test_text_and_result_blocks_are_joined(self, config_dir: Path) -> None:
        (entry,) = read_around(config_dir, 'user-9', 0).entries

        assert entry.text == 'first\nsecond'

    def test_only_a_hook_that_blocked_is_shown_with_its_masked_reason(
        self, config_dir: Path
    ) -> None:
        _, first, second = read_around(config_dir, 'user-30', 2).entries

        assert (first.role, first.text) == ('hook', f'PreToolUse:Bash\nno {MASK} here')
        assert (second.role, second.text) == ('hook', 'PreToolUse:Bash\nplain reason')

    def test_an_entry_of_a_subagent_is_found(self, config_dir: Path) -> None:
        excerpt = read_around(config_dir, 'user-20')

        assert [entry.text for entry in excerpt.entries] == ['inside the agent']

    def test_a_missing_entry_is_an_error(self, config_dir: Path) -> None:
        with pytest.raises(EntryNotFoundError):
            read_around(config_dir, 'nowhere')

    @pytest.mark.parametrize('session_id', ['s2', '*', '../app/s1'])
    def test_a_missing_session_is_an_error(self, config_dir: Path, session_id: str) -> None:
        with pytest.raises(SessionNotFoundError):
            read_excerpt(config_dir, EntryReference(session_id=session_id, entry_uuid='user-1'))

    def test_a_missing_projects_folder_is_an_error(self, tmp_path: Path) -> None:
        with pytest.raises(ArchiveMissingError):
            read_around(tmp_path, 'user-1')


class TestReadLargeTranscripts:
    def test_the_cut_comes_after_masking(self, config_dir: Path) -> None:
        excerpt = read_around(config_dir, 'user-8', 0)

        (entry,) = excerpt.entries
        end = f' {MASK} the error'
        half = TEXT_LIMIT // 2
        kept_end = 'x' * (half - len(end)) + end
        assert entry.text == f'{"x" * half}\n[cut {len(end)} characters]\n{kept_end}'

    def test_a_transcript_without_the_entry_is_not_decoded(
        self, config_dir: Path, decoded_lines: list[bytes]
    ) -> None:
        read_around(config_dir, 'user-20')

        assert len(decoded_lines) == 1
