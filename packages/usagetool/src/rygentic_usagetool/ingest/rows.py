"""The rows of a transcript, declaring only the fields a parser needs, read one line at a time."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Annotated

import msgspec

from rygentic_usagetool.ingest.programs import keep_name

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

IGNORED_TYPES = frozenset({
    'agent-name',
    'agent-setting',
    'api-request',
    'api-request-blob',
    'api-request-route',
    'api-request-shape',
    'artifact-autoreact-ledger',
    'artifact-comment-monitor',
    'atis-latch',
    'bridge-session',
    'call-started',
    'continued-in',
    'data-flow-records',
    'declined-call',
    'file-history-snapshot',
    'fork-context-ref',
    'frame-link',
    'last-prompt',
    'mode',
    'permission-mode',
    'queue-operation',
    'relocated',
    'repl-mode',
    'session-owner',
    'summary',
    'tools-used',
})


type Timestamp = Annotated[datetime, msgspec.Meta(tz=True)]


class ToolInput(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    file_path: object = None
    command: object = None
    skill: object = None


class Block(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    type: str | None = None
    text: str | None = None
    id: str | None = None
    name: str | None = None
    input: ToolInput | None = None
    tool_use_id: str | None = None
    is_error: bool | None = None
    content: str | tuple[Block, ...] | None = None


type Content = str | tuple[Block, ...] | None


class Usage(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_input_tokens: int | None = None
    cache_creation_input_tokens: int | None = None


class UserMessage(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    content: Content = None


class AssistantMessage(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    id: str | None = None
    model: str | None = None
    content: Content = None
    usage: Usage | None = None


class Origin(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    kind: str | None = None


class GitCommit(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    sha: str | None = None
    kind: str | None = None
    branch: str | None = None


class GitPush(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    branch: str | None = None


class GitPullRequest(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    number: int | None = None
    url: str | None = None
    action: str | None = None


class GitBranch(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    ref: str | None = None
    action: str | None = None


class GitOperation(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    commit: GitCommit | None = None
    push: GitPush | None = None
    pr: GitPullRequest | None = None
    branch: GitBranch | None = None


class ToolUseResult(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    git_operation: GitOperation | None = None


TOOL_USE_RESULT_DECODER = msgspec.json.Decoder(ToolUseResult)


class EntryRow(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    uuid: str
    timestamp: Timestamp
    cwd: str | None = None
    git_branch: str | None = None
    version: str | None = None
    session_id: str | None = None
    entrypoint: str | None = None
    is_virtual: bool | None = None
    is_meta: bool | None = None
    is_compact_summary: bool | None = None
    agent_id: str | None = None


class UserRow(EntryRow, frozen=True, kw_only=True):
    prompt_id: str | None = None
    turn_origin: str | None = None
    origin: Origin | None = None
    tool_denial_kind: str | None = None
    interrupted_message_id: str | None = None
    tool_use_result: msgspec.Raw = msgspec.Raw(b'null')
    message: UserMessage | None = None

    @property
    def git_operation(self) -> GitOperation | None:
        try:
            return TOOL_USE_RESULT_DECODER.decode(self.tool_use_result).git_operation
        except msgspec.DecodeError:
            return None


class AssistantRow(EntryRow, frozen=True, kw_only=True):
    effort: str | None = None
    attribution_skill: str | None = None
    attribution_plugin: str | None = None
    attribution_mcp_server: str | None = None
    is_api_error_message: bool | None = None
    error: object = None
    message: AssistantMessage | None = None


class CompactMetadata(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    trigger: str | None = None
    pre_tokens: int | None = None
    post_tokens: int | None = None


class SystemRow(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    subtype: str | None = None
    uuid: str | None = None
    timestamp: Timestamp | None = None
    duration_ms: float | None = None
    compact_metadata: CompactMetadata | None = None


class Attachment(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    type: str | None = None
    hook_event: str | None = None
    hook_name: str | None = None
    tool_use_id: str | None = msgspec.field(default=None, name='toolUseID')
    duration_ms: float | None = None
    exit_code: int | None = None


class AttachmentRow(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    uuid: str | None = None
    timestamp: Timestamp | None = None
    attachment: Attachment | None = None


class CostStateRow(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    total_cost_usd: float | None = msgspec.field(default=None, name='totalCostUSD')
    total_lines_added: int | None = None
    total_lines_removed: int | None = None


class PullRequestRow(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    pr_number: int | None = None
    pr_url: str | None = None
    pr_repository: str | None = None
    timestamp: Timestamp | None = None


class TitleRow(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    custom_title: str | None = None
    ai_title: str | None = None


class WorktreeSession(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    original_cwd: str | None = None


class WorktreeStateRow(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    worktree_session: WorktreeSession | None = None


type Row = (
    UserRow
    | AssistantRow
    | SystemRow
    | AttachmentRow
    | CostStateRow
    | PullRequestRow
    | TitleRow
    | WorktreeStateRow
)


class RowHeader(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    type: str


HEADER_DECODER = msgspec.json.Decoder(RowHeader)

ROW_DECODERS: frozendict[str, msgspec.json.Decoder[Row]] = frozendict({
    'user': msgspec.json.Decoder(UserRow),
    'assistant': msgspec.json.Decoder(AssistantRow),
    'system': msgspec.json.Decoder(SystemRow),
    'attachment': msgspec.json.Decoder(AttachmentRow),
    'cost-state': msgspec.json.Decoder(CostStateRow),
    'pr-link': msgspec.json.Decoder(PullRequestRow),
    'custom-title': msgspec.json.Decoder(TitleRow),
    'ai-title': msgspec.json.Decoder(TitleRow),
    'worktree-state': msgspec.json.Decoder(WorktreeStateRow),
})


def list_blocks(content: Content) -> tuple[Block, ...]:
    return content if isinstance(content, tuple) else ()


def join_text(content: Content) -> str:
    if isinstance(content, str):
        return content

    blocks = list_blocks(content)
    return ''.join(
        block.text for block in blocks if block.type == 'text' and block.text is not None
    )


def decode_row(line: bytes) -> Row | str:
    row_type = HEADER_DECODER.decode(line).type
    decoder = ROW_DECODERS.get(row_type)
    return decoder.decode(line) if decoder else row_type


@dataclass(slots=True, kw_only=True)
class RowReader:
    rows: int = 0
    skipped_rows: int = 0
    unknown_types: Counter[str] = field(default_factory=Counter)

    def read_line(self, line: bytes) -> Row | None:
        self.rows += 1
        try:
            decoded = decode_row(line)
        except msgspec.DecodeError, RecursionError:
            self.skipped_rows += 1
            return None

        if not isinstance(decoded, str):
            return decoded

        if decoded not in IGNORED_TYPES:
            self.unknown_types['unknown' if keep_name(decoded) is None else decoded] += 1

        return None

    def read_rows(self, lines: Iterable[bytes]) -> Iterator[Row]:
        return filter(None, map(self.read_line, lines))
