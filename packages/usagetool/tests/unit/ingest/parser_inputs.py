"""The strategies, builders and doubles that the parser tests share."""

import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from pathlib import PurePath
from typing import TYPE_CHECKING

import msgspec
from hypothesis import strategies as st
from rygentic_usagetool.ingest.calls import CallPairing
from rygentic_usagetool.ingest.thread import TranscriptThread
from rygentic_usagetool.ingest.transcript import TranscriptOrigin, TranscriptReader

from packages.usagetool.tests.records import REPOSITORY, STARTED_AT
from packages.usagetool.tests.transcripts import build_entry

if TYPE_CHECKING:
    from collections.abc import Iterable

    from rygentic_usagetool.ingest.records import CallRecord
    from rygentic_usagetool.ingest.rows import Row

    from packages.usagetool.tests.transcripts import TranscriptRow

LEAK_MARK = 'Zq9secretZq9'
STRING_LIMITS = frozendict({
    'program': 64,
    'skill': 64,
    'command': 64,
    'file_path': 1024,
    'repository': 1024,
})


def pad_text(parts: tuple[str, int, str]) -> str:
    head, length, tail = parts
    return head + 'a' * length + tail


def hide_secret(text: str) -> str:
    return f'{LEAK_MARK} {text} {LEAK_MARK}'


short_texts = st.text(max_size=20)
long_texts = st.tuples(
    st.text(max_size=3),
    st.sampled_from((63, 64, 65, 255, 256, 257, 1023, 1024, 1025, 4000)),
    st.text(max_size=3),
).map(pad_text)
free_texts = short_texts | long_texts
secrets = short_texts.map(hide_secret)
folder_names = st.from_regex(r'[a-z][a-z0-9_]{0,8}', fullmatch=True)


def is_control(character: str) -> bool:
    return unicodedata.category(character) in {'Cc', 'Zl', 'Zp'}


def is_within(value: str, limit: int) -> bool:
    return len(value) <= limit and not any(map(is_control, value))


def find_out_of_bounds(record: msgspec.Struct) -> dict[str, str]:
    return {
        name: value
        for name, value in msgspec.structs.asdict(record).items()
        if isinstance(value, str) and not is_within(value, STRING_LIMITS.get(name, 256))
    }


def stamp_milliseconds(milliseconds: int) -> str:
    return (STARTED_AT + timedelta(milliseconds=milliseconds)).isoformat()


def build_result(
    call_id: str, content: object, *, milliseconds: int = 0, **fields: object
) -> TranscriptRow:
    block = {'type': 'tool_result', 'tool_use_id': call_id, 'content': content}
    block['is_error'] = fields.pop('is_error', False)
    entry = build_entry('user', 0, message={'content': [block]}, **fields)
    return entry | {'timestamp': stamp_milliseconds(milliseconds)}


TEXT_KEYS = (
    *('cwd', 'gitBranch', 'version', 'entrypoint', 'title', 'originalCwd', 'promptId', 'uuid'),
    *('turnOrigin', 'originKind', 'agentId', 'messageId', 'model', 'effort', 'skill', 'plugin'),
    *('error', 'callId', 'tool', 'filePath', 'command', 'denial', 'hookEvent', 'hookName'),
    *('toolUseId', 'trigger', 'branch', 'url', 'prompt', 'inputSkill'),
)
PLAIN_TEXTS = frozendict(dict.fromkeys(TEXT_KEYS, 'plain'))
repository_paths = free_texts.map(f'{REPOSITORY}/'.__add__)
text_fields = st.fixed_dictionaries(
    dict.fromkeys(TEXT_KEYS, free_texts)
    | {
        'cwd': st.just(REPOSITORY) | free_texts,
        'filePath': repository_paths | free_texts,
        'tool': st.sampled_from(('Skill', 'Bash')) | free_texts,
    }
)


@dataclass(slots=True, kw_only=True, frozen=True)
class PrefixLocator:
    def locate(self, cwd: str) -> str:
        return REPOSITORY if cwd.startswith(REPOSITORY) else cwd


ORIGIN = TranscriptOrigin(
    source_id='/config/s1.jsonl',
    session_id='s1',
    fingerprint='1:1',
    parser_version=1,
    read_at=STARTED_AT,
)
READER = TranscriptReader(locator=PrefixLocator(), temp_folders=(PurePath('/scratch'),))


def pair_parsed_rows(
    rows: Iterable[Row], *, repository: PurePath, agent_id: str | None = None
) -> list[CallRecord]:
    thread = TranscriptThread(session_id='s1', agent_id=agent_id)
    pairing = CallPairing(thread=thread, repository=repository)
    for row in rows:
        thread.add_row(row)
        pairing.add_row(row)

    return pairing.list_calls()
