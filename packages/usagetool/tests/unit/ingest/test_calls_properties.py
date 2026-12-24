"""Properties of pairing tool uses with their results into call records."""

from dataclasses import dataclass
from itertools import chain
from pathlib import PurePath
from typing import TYPE_CHECKING

import msgspec
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_usagetool.ingest.calls import pair_calls
from rygentic_usagetool.ingest.rows import RowReader

from packages.usagetool.tests.records import REPOSITORY
from packages.usagetool.tests.transcripts import (
    build_entry,
    build_prompt,
    build_tool_use,
    encode_lines,
)
from packages.usagetool.tests.unit.ingest.parser_inputs import (
    LEAK_MARK,
    build_result,
    folder_names,
    free_texts,
    is_within,
    secrets,
    short_texts,
    stamp_milliseconds,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import CallRecord

    from packages.usagetool.tests.transcripts import TranscriptRow

PROGRAM_CHARACTERS = frozenset('_.+-')


def pair_rows(*rows: TranscriptRow) -> list[CallRecord]:
    parsed = RowReader().read_rows(encode_lines(*rows))
    return pair_calls(parsed, session_id='s1', repository=PurePath(REPOSITORY))


@dataclass(slots=True, kw_only=True, frozen=True)
class Answer:
    text: str
    milliseconds: int
    denial: str | None
    is_error: bool
    is_split: bool

    @property
    def content(self) -> object:
        if not self.is_split:
            return self.text

        return [{'type': 'text', 'text': self.text}, {'type': 'image', 'text': 'no'}]

    @property
    def status(self) -> str:
        if self.denial is None:
            return 'error' if self.is_error else 'ok'

        return 'interrupted' if self.denial == 'interrupted' else 'denied'

    @property
    def kept_denial(self) -> str | None:
        if self.denial is None:
            return None

        return self.denial if self.denial and is_within(self.denial, 256) else 'unknown'

    @property
    def duration_ms(self) -> int | None:
        return self.milliseconds if self.milliseconds >= 0 else None

    def build_row(self, call_id: str) -> TranscriptRow:
        return build_result(
            call_id,
            self.content,
            milliseconds=self.milliseconds,
            is_error=self.is_error,
            toolDenialKind=self.denial,
        )


answers = st.builds(
    Answer,
    text=free_texts,
    milliseconds=st.integers(-5000, 5000),
    denial=st.none() | st.sampled_from(('interrupted', 'user-rejected', '')) | free_texts,
    is_error=st.booleans(),
    is_split=st.booleans(),
)


@dataclass(slots=True, kw_only=True, frozen=True)
class Exchange:
    rows: tuple[TranscriptRow, ...]
    answers: dict[str, Answer | None]


@st.composite
def exchanges(draw: st.DrawFn) -> Exchange:
    call_ids = draw(st.lists(folder_names, min_size=1, max_size=5, unique=True))
    given_answers = {call_id: draw(st.none() | answers) for call_id in call_ids}
    repeats = draw(st.lists(st.sampled_from(call_ids), max_size=4))
    order = draw(st.permutations(list(chain(call_ids, call_ids, repeats))))
    rows: list[TranscriptRow] = []
    seen: dict[str, int] = {}
    for call_id in order:
        occurrence = seen.get(call_id, 0)
        seen[call_id] = occurrence + 1
        answer = given_answers[call_id]
        if occurrence == 0 or (occurrence > 1 and draw(st.booleans())):
            use = build_tool_use('Bash', {}, call_id=call_id)
            rows.append(use | {'timestamp': stamp_milliseconds(0)})
            continue

        if answer is None:
            continue

        later = draw(answers) if occurrence > 1 else answer
        rows.append(later.build_row(call_id))

    return Exchange(rows=tuple(rows), answers=given_answers)


class TestPairing:
    @given(exchange=exchanges())
    @example(
        exchange=Exchange(
            rows=(build_tool_use('Bash', {}), build_result('c1', '', milliseconds=1000)),
            answers={
                'c1': Answer(text='', milliseconds=0, denial=None, is_error=False, is_split=False)
            },
        )
    ).via('a result at the very time of its use')
    def test_every_use_gives_one_record_with_its_first_result(self, exchange: Exchange) -> None:
        calls = pair_rows(*exchange.rows)

        paired = sorted(
            (
                call.call_id,
                call.status,
                call.denial,
                call.error_kind is not None,
                call.duration_ms,
                call.result_bytes,
            )
            for call in calls
        )

        expected = sorted(
            (call_id, 'unfinished', None, False, None, 0)
            if answer is None
            else (
                call_id,
                answer.status,
                answer.kept_denial,
                answer.status == 'error',
                answer.duration_ms,
                len(answer.text.encode()),
            )
            for call_id, answer in exchange.answers.items()
        )
        assert paired == expected

    @given(call_id=folder_names, other=folder_names, text=short_texts)
    def test_only_a_tool_use_with_an_id_and_a_name_is_a_call(
        self, call_id: str, other: str, text: str
    ) -> None:
        blocks = [
            {'type': 'text', 'id': call_id, 'name': 'Bash', 'text': text},
            {'type': 'tool_use', 'name': 'Bash'},
            {'type': 'tool_use', 'id': call_id},
            {'type': 'tool_use', 'id': other, 'name': 'Read'},
        ]
        echo = {'type': 'text', 'tool_use_id': other, 'content': text}
        reply = build_entry('assistant', 1, message={'content': blocks})
        silent = build_entry('assistant', 3)

        (call,) = pair_rows(reply, build_entry('user', 2, message={'content': [echo]}), silent)

        assert {call.call_id: call.status} == {other: 'unfinished'}


command_forms = st.sampled_from((
    ('git commit -m {}', 'git'),
    ('/usr/bin/curl -d {}', 'curl'),
    ("TOKEN='{}' curl https://example.test", 'curl'),
    ('cd /srv/app && make {}', 'make'),
))


class TestKeptText:
    @given(
        tool=st.sampled_from(('Bash', 'Read', 'Edit', 'Write', 'Skill', 'Agent', 'mcp__a__b')),
        form=command_forms,
        secret=secrets,
    )
    def test_no_prompt_input_or_result_text_reaches_a_record(
        self, tool: str, form: tuple[str, str], secret: str
    ) -> None:
        template, first_word = form
        shell_safe = secret.replace("'", '')
        tool_input = {
            'command': template.format(shell_safe),
            'file_path': '/srv/' + secret.replace('/', '_'),
            'skill': secret,
            'content': secret,
            'old_string': secret,
            'prompt': secret,
        }
        blocks = [
            {'type': 'text', 'text': secret},
            {'type': 'tool_use', 'id': 'c1', 'name': tool, 'input': tool_input},
        ]
        reply = build_entry('assistant', 1, message={'content': blocks})
        result = build_result('c1', secret, is_error=True, toolUseResult=secret)

        (call,) = pair_rows(build_prompt('p1', secret), reply, result)

        program = first_word if tool == 'Bash' else None
        assert call.program == program
        assert call.file_path is None
        assert call.skill is None
        assert LEAK_MARK.encode() not in msgspec.json.encode(call)

    @given(tool=st.sampled_from(('Bash', 'Monitor', 'PowerShell')), command=free_texts)
    @example(tool='Bash', command='a' * 65).via('a program one over its limit')
    def test_program_is_a_plain_word_of_the_command_or_missing(
        self, tool: str, command: str
    ) -> None:
        (call,) = pair_rows(build_tool_use(tool, {'command': command}))

        program = call.program or ''

        assert program in command
        assert len(program) <= 64
        assert {c for c in program if not (c.isalnum() or c in PROGRAM_CHARACTERS)} == set()
