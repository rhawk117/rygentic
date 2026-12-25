"""Writes made-up sessions the way Claude Code stores them, one JSON row per line."""

import json
import re
from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING
from uuid import NAMESPACE_URL, uuid5

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime
    from pathlib import Path
    from uuid import UUID

type Row = dict[str, object]

THINKING_SECONDS = 6
PAUSE_SECONDS = 90
NOT_SLUG = re.compile(r'[^A-Za-z0-9]')


@dataclass(slots=True, kw_only=True, frozen=True)
class Call:
    tool: str
    given: Mapping[str, str]
    result: str
    seconds: int = 2
    is_error: bool = False
    denial: str | None = None


@dataclass(slots=True, kw_only=True, frozen=True)
class Turn:
    prompt: str
    calls: tuple[Call, ...]
    reply: str


@dataclass(slots=True, kw_only=True, frozen=True)
class Session:
    title: str
    folder: str
    started_at: datetime
    turns: tuple[Turn, ...]
    cost_usd: float

    @property
    def session_id(self) -> UUID:
        return uuid5(NAMESPACE_URL, f'{self.folder} {self.title} {self.started_at.isoformat()}')

    @property
    def slug(self) -> str:
        return NOT_SLUG.sub('-', self.folder)


@dataclass(slots=True, kw_only=True)
class TranscriptWriter:
    session: Session
    now: datetime
    rows: list[Row] = field(default_factory=list)

    def name_part(self, kind: str) -> str:
        return str(uuid5(self.session.session_id, f'{kind} {len(self.rows)}'))

    def wait(self, seconds: int) -> None:
        self.now += timedelta(seconds=seconds)

    def add_row(self, row_type: str, **fields: object) -> None:
        parent = self.rows[-1]['uuid'] if self.rows else None
        entry: Row = {
            'parentUuid': parent,
            'isSidechain': False,
            'userType': 'external',
            'entrypoint': 'cli',
            'cwd': self.session.folder,
            'sessionId': str(self.session.session_id),
            'version': '2.1.358',
            'gitBranch': 'main',
            'type': row_type,
            'uuid': self.name_part('row'),
            'timestamp': self.now.isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
        }
        self.rows.append(entry | fields)

    def add_response(self, block: Row) -> None:
        self.wait(THINKING_SECONDS)
        usage = {
            'input_tokens': 4,
            'output_tokens': 180,
            'cache_read_input_tokens': 24_000 + 900 * len(self.rows),
            'cache_creation_input_tokens': 900,
        }
        message = {
            'id': f'msg_{self.name_part("message")}',
            'type': 'message',
            'role': 'assistant',
            'model': 'claude-opus-5-6',
            'content': [block],
            'usage': usage,
        }
        self.add_row('assistant', message=message)

    def add_call(self, call: Call, prompt_id: str) -> None:
        call_id = f'toolu_{self.name_part("call")}'
        self.add_response({
            'type': 'tool_use',
            'id': call_id,
            'name': call.tool,
            'input': dict(call.given),
        })
        self.wait(call.seconds)
        block = {
            'type': 'tool_result',
            'tool_use_id': call_id,
            'content': call.result,
            'is_error': call.is_error,
        }
        denial = {'toolDenialKind': call.denial} if call.denial else {}
        message = {'role': 'user', 'content': [block]}
        self.add_row('user', promptId=prompt_id, message=message, **denial)

    def add_turn(self, turn: Turn) -> None:
        self.wait(PAUSE_SECONDS)
        started_at = self.now
        prompt_id = self.name_part('prompt')
        message = {'role': 'user', 'content': turn.prompt}
        self.add_row('user', promptId=prompt_id, message=message)
        for call in turn.calls:
            self.add_call(call, prompt_id)

        self.add_response({'type': 'text', 'text': turn.reply})
        active_ms = (self.now - started_at) // timedelta(milliseconds=1)
        self.add_row('system', subtype='turn_duration', durationMs=active_ms)

    def add_summary(self) -> None:
        session_id = str(self.session.session_id)
        title: Row = {'type': 'ai-title', 'aiTitle': self.session.title, 'sessionId': session_id}
        cost: Row = {
            'type': 'cost-state',
            'sessionId': session_id,
            'totalCostUSD': self.session.cost_usd,
            'totalLinesAdded': 12 * len(self.session.turns),
            'totalLinesRemoved': 5 * len(self.session.turns),
        }
        self.rows.extend((title, cost))


def write_session(config_folder: Path, session: Session) -> None:
    writer = TranscriptWriter(session=session, now=session.started_at)
    for turn in session.turns:
        writer.add_turn(turn)

    writer.add_summary()
    path = config_folder.joinpath('projects', session.slug, f'{session.session_id}.jsonl')
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(row) + '\n' for row in writer.rows]
    path.write_text(''.join(lines), encoding='utf-8')
