from typing import TYPE_CHECKING

import msgspec
from rygentic_usagetool.ingest.activity import EventLog, HookLog, ResponseLog
from rygentic_usagetool.ingest.rows import RowReader
from rygentic_usagetool.ingest.thread import TranscriptThread

from packages.usagetool.tests.transcripts import (
    build_entry,
    build_hook,
    build_prompt,
    build_reply,
    build_system,
    build_tool_result,
    encode_lines,
    stamp,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import EventRecord, HookRecord, ResponseRecord

    from packages.usagetool.tests.transcripts import TranscriptRow

PULL_REQUEST = 'https://github.com/o/r/pull/1'


def read_responses(*rows: TranscriptRow) -> list[ResponseRecord]:
    thread = TranscriptThread(session_id='s1')
    log = ResponseLog(thread=thread)
    for row in RowReader().read_rows(encode_lines(*rows)):
        thread.add_row(row)
        log.add_row(row)

    return log.list_responses()


def read_hooks(*rows: TranscriptRow) -> list[HookRecord]:
    log = HookLog(thread=TranscriptThread(session_id='s1'))
    for row in RowReader().read_rows(encode_lines(*rows)):
        log.add_row(row)

    return log.list_hooks()


def read_events(*rows: TranscriptRow) -> list[EventRecord]:
    log = EventLog(thread=TranscriptThread(session_id='s1'))
    for row in RowReader().read_rows(encode_lines(*rows)):
        log.add_row(row)

    return log.list_events()


class TestResponseLog:
    def test_rows_of_one_message_are_one_response(self) -> None:
        first = build_reply(output_tokens=2)
        last = build_reply(seconds=4, output_tokens=9)

        (response,) = read_responses(build_prompt('p1'), first, last)

        assert (response.turn_id, response.output_tokens, response.at.second) == ('p1', 9, 1)
        assert (response.input_tokens, response.cache_read_tokens) == (3, 7)

    def test_virtual_and_synthetic_rows_are_no_response(self) -> None:
        virtual = build_reply('m1', isVirtual=True)
        synthetic = build_reply('m2', isApiErrorMessage=True)

        assert read_responses(virtual, synthetic) == []


class TestHookLog:
    def test_outcome_rows_are_hook_runs(self) -> None:
        hooks = read_hooks(
            build_hook('hook_success', durationMs=12),
            build_hook('hook_blocking_error'),
            build_hook('hook_non_blocking_error'),
            build_hook('hook_cancelled'),
        )

        assert [(hook.outcome, hook.duration_ms) for hook in hooks] == [
            ('success', 12),
            ('blocked', None),
            ('failed', None),
            ('cancelled', None),
        ]

    def test_context_with_an_outcome_row_is_not_counted_again(self) -> None:
        context = build_hook('hook_additional_context', content='secret')

        assert len(read_hooks(context, build_hook('hook_success'))) == 1

    def test_context_without_an_outcome_row_is_one_success(self) -> None:
        (hook,) = read_hooks(
            build_hook('hook_additional_context', durationMs=5),
            build_hook('hook_system_message'),
        )

        assert (hook.outcome, hook.duration_ms) == ('success', None)


class TestEventLog:
    def test_a_pull_request_is_one_event_per_session(self) -> None:
        link = {'type': 'pr-link', 'prUrl': PULL_REQUEST, 'timestamp': stamp(3)}
        operation = {'pr': {'number': 1, 'url': PULL_REQUEST}, 'push': {'branch': 'topic'}}
        result = build_tool_result(toolUseResult={'gitOperation': operation})

        events = read_events(result, link, link)

        assert [(event.kind, event.detail) for event in events] == [
            ('push', 'topic'),
            ('pull_request', PULL_REQUEST),
        ]

    def test_compaction_keeps_the_token_counts(self) -> None:
        metadata = {'trigger': 'auto', 'preTokens': 900, 'postTokens': 100}

        (event,) = read_events(build_system('compact_boundary', compactMetadata=metadata))

        assert (event.detail, event.tokens_before, event.tokens_after) == ('auto', 900, 100)

    def test_errors_and_interruptions_keep_no_text(self) -> None:
        error = build_entry('assistant', 1, isApiErrorMessage=True, error='sk-secret 500')
        marker = build_prompt('p1', '[Request interrupted by user] sk-secret', seconds=2)

        events = read_events(error, marker)

        assert [event.kind for event in events] == ['api_error', 'interruption']
        assert b'sk-secret' not in msgspec.json.encode(events)
