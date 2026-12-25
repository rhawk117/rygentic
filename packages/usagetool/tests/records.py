from datetime import UTC, datetime

from rygentic_usagetool.ingest.records import (
    AgentRecord,
    CallRecord,
    CommitRecord,
    EventRecord,
    FactBatch,
    HookRecord,
    LabelRecord,
    ResponseRecord,
    SessionRecord,
    SourceRecord,
    TurnRecord,
)

STARTED_AT = datetime(2026, 3, 2, 12, tzinfo=UTC)
REPOSITORY = '/work/app'


def build_source(session_id: str | None = 's1') -> SourceRecord:
    return SourceRecord(
        source_id=f'transcript:{session_id}',
        kind='transcript',
        session_id=session_id,
        fingerprint='1:1',
        parser_version=1,
        read_at=STARTED_AT,
        rows=1,
        skipped_rows=0,
        unknown_types=0,
    )


def build_session(session_id: str = 's1') -> SessionRecord:
    return SessionRecord(
        session_id=session_id,
        repository=REPOSITORY,
        branch='main',
        title=None,
        entrypoint='cli',
        version='2.0.0',
        is_temporary=False,
        has_transcript=True,
        started_at=STARTED_AT,
        ended_at=STARTED_AT,
        cost_usd=0.5,
        lines_added=1,
        lines_removed=0,
    )


def build_turn(session_id: str = 's1') -> TurnRecord:
    return TurnRecord(
        session_id=session_id,
        turn_id=f'{session_id}-turn',
        position=0,
        trigger='human',
        command=None,
        prompt_chars=10,
        started_at=STARTED_AT,
        active_ms=100,
        was_interrupted=False,
    )


def build_response(session_id: str = 's1', response_id: str | None = None) -> ResponseRecord:
    return ResponseRecord(
        response_id=response_id or f'{session_id}-response',
        session_id=session_id,
        turn_id=f'{session_id}-turn',
        agent_id=None,
        at=STARTED_AT,
        model='claude',
        effort=None,
        input_tokens=1,
        output_tokens=2,
        cache_read_tokens=3,
        cache_write_tokens=4,
    )


def build_call(session_id: str = 's1') -> CallRecord:
    return CallRecord(
        call_id=f'{session_id}-call',
        session_id=session_id,
        turn_id=f'{session_id}-turn',
        agent_id=None,
        entry_uuid=f'{session_id}-entry',
        at=STARTED_AT,
        duration_ms=5,
        result_bytes=20,
        tool='Bash',
        program='git',
        file_path=None,
        skill=None,
        plugin=None,
        mcp_server=None,
        is_nested=False,
        status='ok',
        denial=None,
        error_kind=None,
    )


def build_agent(session_id: str = 's1') -> AgentRecord:
    return AgentRecord(
        agent_id=f'{session_id}-agent',
        session_id=session_id,
        parent_agent_id=None,
        agent_type='Explore',
        model=None,
        depth=1,
        started_at=STARTED_AT,
        ended_at=STARTED_AT,
        is_finished=True,
        was_stopped_by_user=False,
    )


def build_hook(session_id: str = 's1') -> HookRecord:
    return HookRecord(
        session_id=session_id,
        agent_id=None,
        at=STARTED_AT,
        event='PreToolUse',
        name='guard',
        outcome='success',
        duration_ms=3,
    )


def build_event(session_id: str = 's1') -> EventRecord:
    return EventRecord(
        session_id=session_id,
        agent_id=None,
        entry_uuid=None,
        at=STARTED_AT,
        kind='compaction',
        detail=None,
        tokens_before=100,
        tokens_after=10,
    )


def build_commit(session_id: str | None = 's1') -> CommitRecord:
    return CommitRecord(
        sha=f'{session_id}-sha',
        repository=REPOSITORY,
        session_id=session_id,
        committed_at=STARTED_AT,
        files=1,
        lines_added=1,
        lines_removed=0,
        is_on_default_branch=True,
        pull_request=None,
    )


def build_label(session_id: str = 's1') -> LabelRecord:
    return LabelRecord(session_id=session_id, group='outcome', label='achieved', count=1)


def build_batch(session_id: str = 's1') -> FactBatch:
    return FactBatch(
        source=build_source(session_id),
        sessions=(build_session(session_id),),
        turns=(build_turn(session_id),),
        responses=(build_response(session_id),),
        calls=(build_call(session_id),),
        agents=(build_agent(session_id),),
        hooks=(build_hook(session_id),),
        events=(build_event(session_id),),
        commits=(build_commit(session_id),),
        labels=(build_label(session_id),),
    )
