"""Builds the lines of made-up transcripts."""

from datetime import timedelta
from typing import TYPE_CHECKING

import msgspec

from packages.usagetool.tests.records import REPOSITORY, STARTED_AT

if TYPE_CHECKING:
    from pathlib import Path

type TranscriptRow = dict[str, object]


def stamp(seconds: int) -> str:
    return (STARTED_AT + timedelta(seconds=seconds)).isoformat()


def build_entry(row_type: str, seconds: int, **fields: object) -> TranscriptRow:
    entry: TranscriptRow = {
        'type': row_type,
        'uuid': f'{row_type}-{seconds}',
        'timestamp': stamp(seconds),
        'cwd': REPOSITORY,
    }
    return entry | fields


def build_prompt(
    prompt_id: str, content: object = 'go', *, seconds: int = 0, **fields: object
) -> TranscriptRow:
    message = {'content': content}
    return build_entry('user', seconds, promptId=prompt_id, message=message, **fields)


def build_tool_result(call_id: str = 'c1', *, seconds: int = 2, **fields: object) -> TranscriptRow:
    block = {'type': 'tool_result', 'tool_use_id': call_id, 'content': 'done'}
    return build_entry('user', seconds, message={'content': [block]}, **fields)


def build_reply(
    message_id: str = 'm1', *, seconds: int = 1, output_tokens: int = 5, **fields: object
) -> TranscriptRow:
    usage = {'input_tokens': 3, 'output_tokens': output_tokens, 'cache_read_input_tokens': 7}
    message = {'id': message_id, 'model': 'opus', 'content': [], 'usage': usage}
    return build_entry('assistant', seconds, message=message, **fields)


def build_tool_use(
    name: str, tool_input: object, *, call_id: str = 'c1', **fields: object
) -> TranscriptRow:
    block = {'type': 'tool_use', 'id': call_id, 'name': name, 'input': tool_input}
    message = {'id': 'm1', 'model': 'opus', 'content': [block]}
    return build_entry('assistant', 1, message=message, **fields)


def build_system(subtype: str, *, seconds: int = 3, **fields: object) -> TranscriptRow:
    return build_entry('system', seconds, subtype=subtype, **fields)


def build_hook(attachment_type: str, *, seconds: int = 3, **fields: object) -> TranscriptRow:
    attachment = {
        'type': attachment_type,
        'hookEvent': 'PreToolUse',
        'hookName': 'PreToolUse:Bash',
        'toolUseID': 'c1',
    } | fields
    return build_entry('attachment', seconds, attachment=attachment)


def encode_lines(*rows: TranscriptRow) -> list[bytes]:
    return [msgspec.json.encode(row) + b'\n' for row in rows]


def write_transcript(path: Path, *rows: TranscriptRow) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b''.join(encode_lines(*rows)))
    return path
