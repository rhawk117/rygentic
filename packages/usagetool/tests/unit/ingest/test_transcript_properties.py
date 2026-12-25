"""Properties of the fact batch that the rows of one transcript give."""

from collections import Counter
from copy import replace
from itertools import chain
from operator import attrgetter
from typing import TYPE_CHECKING

import msgspec
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_usagetool.ingest.rows import Usage
from rygentic_usagetool.ingest.transcript import AgentMeta, Subagent

from packages.usagetool.tests.records import REPOSITORY
from packages.usagetool.tests.transcripts import (
    build_entry,
    build_hook,
    build_prompt,
    build_reply,
    build_system,
    build_tool_result,
    build_tool_use,
    encode_lines,
)
from packages.usagetool.tests.unit.ingest.parser_inputs import (
    LEAK_MARK,
    ORIGIN,
    PLAIN_TEXTS,
    READER,
    find_out_of_bounds,
    folder_names,
    free_texts,
    is_within,
    secrets,
    text_fields,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import FactBatch

    from packages.usagetool.tests.transcripts import TranscriptRow

USAGE_KEYS = Usage.__struct_fields__
TOKEN_FIELDS = ('input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_write_tokens')
usages = st.fixed_dictionaries(dict.fromkeys(USAGE_KEYS, st.integers(0, 10**6)))
response_usages = st.dictionaries(folder_names, usages, min_size=1, max_size=4)


def read_lines(lines: list[bytes]) -> FactBatch:
    return READER.read_session(lines, ORIGIN)


def build_response_row(message_id: str, usage: object, **fields: object) -> TranscriptRow:
    message = {'id': message_id, 'model': 'opus', 'content': [], 'usage': usage}
    return build_entry('assistant', 1, message=message, **fields)


class TestResponses:
    @given(responses=response_usages, nested=response_usages, data=st.data())
    def test_repeated_and_nested_rows_change_no_response_and_no_token_total(
        self,
        responses: dict[str, dict[str, int]],
        nested: dict[str, dict[str, int]],
        data: st.DataObject,
    ) -> None:
        rows = [build_response_row(key, usage) for key, usage in responses.items()]
        repeats = data.draw(st.lists(st.sampled_from(rows), max_size=8), label='repeats')
        nested_ids = data.draw(st.lists(st.sampled_from((*responses, *nested))), label='nested')
        virtual = [
            build_response_row(key, nested.get(key, {}), isVirtual=True) for key in nested_ids
        ]
        order = data.draw(st.permutations(list(chain(rows, repeats, virtual))), label='order')

        batch = read_lines(encode_lines(*order))

        expected = {
            key: tuple(usage[name] for name in USAGE_KEYS) for key, usage in responses.items()
        }
        counts = map(attrgetter(*TOKEN_FIELDS), batch.responses)
        ids = map(attrgetter('response_id'), batch.responses)
        assert len(batch.responses) == len(responses)
        assert dict(zip(ids, counts, strict=True)) == expected


SESSION_LINES = tuple(
    encode_lines(
        build_prompt('p1'),
        build_reply(),
        build_tool_use('Bash', {'command': 'ls'}),
        build_tool_result(),
        build_hook('hook_success'),
        build_system('turn_duration', durationMs=5),
        {'type': 'custom-title', 'customTitle': 'mine'},
        {'type': 'cost-state', 'totalCostUSD': 1.5},
    )
)


@st.composite
def cut_lines(draw: st.DrawFn) -> bytes:
    line = draw(st.sampled_from(SESSION_LINES))
    return line[: draw(st.integers(0, len(line) - 3))]


broken_lines = (
    cut_lines()
    | st.binary(max_size=30)
    | st.sampled_from((
        b'[]',
        b'{"uuid":"u"}',
        b'{"type":5}',
        b'{"type":"user"}',
        b'{"type":"user","uuid":"u","timestamp":"soon"}',
        b'{"type":"user","uuid":"u","timestamp":"2026-03-02T12:00:00"}',
        b'{"type":"\xff"}',
        b'[' * 100_000,
    ))
)
unknown_names = free_texts.map('new-'.__add__)


class TestTolerance:
    @given(
        broken=st.lists(broken_lines, max_size=4),
        unknown=st.lists(unknown_names, max_size=4),
        ignored=st.lists(st.sampled_from(('mode', 'summary', 'queue-operation')), max_size=3),
        data=st.data(),
    )
    def test_broken_lines_and_unknown_types_change_only_their_counts(
        self, broken: list[bytes], unknown: list[str], ignored: list[str], data: st.DataObject
    ) -> None:
        clean = read_lines(list(SESSION_LINES))
        other = encode_lines(*({'type': name} for name in chain(unknown, ignored)))
        lines = list(SESSION_LINES)
        for line in chain(broken, other):
            lines.insert(data.draw(st.integers(0, len(lines))), line)

        batch = read_lines(lines)

        counted = [name if is_within(name, 256) else 'unknown' for name in unknown]
        source = msgspec.structs.replace(
            clean.source,
            rows=len(lines),
            skipped_rows=len(broken),
            unknown_types=len(unknown),
        )
        assert batch == replace(clean, source=source, unknown_types=dict(Counter(counted)))


def build_rows(texts: dict[str, str], extra: str, prompt: object) -> tuple[TranscriptRow, ...]:
    entry = {
        key: texts[key] for key in ('cwd', 'gitBranch', 'version', 'entrypoint', 'uuid', 'agentId')
    }
    tool_input = {
        'command': texts['command'],
        'file_path': texts['filePath'],
        'skill': texts['inputSkill'],
        'content': extra,
    }
    blocks = [
        {'type': 'text', 'text': extra},
        {'type': 'tool_use', 'id': texts['callId'], 'name': texts['tool'], 'input': tool_input},
    ]
    message = {'id': texts['messageId'], 'model': texts['model'], 'content': blocks}
    result = {'type': 'tool_result', 'tool_use_id': texts['callId'], 'content': extra}
    git = {'push': {'branch': texts['branch']}, 'pr': {'url': texts['url']}}
    origin = {'kind': texts['originKind']}
    return (
        build_prompt(
            texts['promptId'],
            prompt,
            turnOrigin=texts['turnOrigin'],
            origin=origin,
            **entry,
        ),
        build_entry(
            'assistant',
            1,
            message=message,
            effort=texts['effort'],
            attributionSkill=texts['skill'],
            attributionPlugin=texts['plugin'],
            **entry,
        ),
        build_entry(
            'user',
            2,
            message={'content': [result]},
            toolUseResult={'gitOperation': git, 'stdout': extra},
            toolDenialKind=texts['denial'],
            **entry,
        ),
        build_entry(
            'assistant', 3, message=message, isApiErrorMessage=True, error=texts['error'], **entry
        ),
        build_hook(
            'hook_success',
            hookEvent=texts['hookEvent'],
            hookName=texts['hookName'],
            toolUseID=texts['toolUseId'],
            stdout=extra,
        ),
        build_system(
            'compact_boundary', uuid=texts['uuid'], compactMetadata={'trigger': texts['trigger']}
        ),
        {'type': 'custom-title', 'customTitle': texts['title']},
        {'type': 'worktree-state', 'worktreeSession': {'originalCwd': texts['originalCwd']}},
    )


list_tables = attrgetter('sessions', 'turns', 'responses', 'calls', 'agents', 'hooks', 'events')


class TestKeptText:
    @given(
        secret=secrets,
        template=st.sampled_from((
            '{}',
            '<command-name>/commit</command-name><command-args>{}</command-args>',
            '<command-message>{}</command-message>',
            '<local-command-stdout>{}',
            '[Request interrupted {}',
        )),
        as_blocks=st.booleans(),
    )
    def test_prompt_reply_input_and_result_text_appears_in_no_field(
        self, secret: str, template: str, *, as_blocks: bool
    ) -> None:
        text = template.format(secret)
        content = [{'type': 'text', 'text': text}] if as_blocks else text
        texts = dict(PLAIN_TEXTS) | {'cwd': REPOSITORY, 'tool': 'Bash', 'command': f'ls {secret}'}
        rows = build_rows(texts, secret, content)

        batch = read_lines(encode_lines(*rows))

        assert batch.source.skipped_rows == 0
        assert LEAK_MARK.encode() not in msgspec.json.encode(batch)

    @pytest.mark.regression
    @given(texts=text_fields)
    @example(texts=dict(PLAIN_TEXTS) | {'skill': 'a' * 65}).via(
        'an attributed skill one over its limit'
    )
    def test_every_saved_string_of_a_batch_is_within_its_bounds(
        self, texts: dict[str, str]
    ) -> None:
        lines = encode_lines(*build_rows(texts, 'out', texts['prompt']))
        meta = AgentMeta(
            agent_type=texts['tool'], model=texts['model'], parent_agent_id=texts['agentId']
        )
        subagent = Subagent(agent_id='g1', meta=meta)

        batches = (read_lines(lines), READER.read_subagent(lines, ORIGIN, subagent))

        records = chain.from_iterable(chain.from_iterable(map(list_tables, batches)))
        over_limit = {
            f'{type(record).__name__}.{key}': value
            for record in records
            for key, value in find_out_of_bounds(record).items()
        }
        assert over_limit == {}


class TestSessionAndAgent:
    @given(title=folder_names)
    def test_session_keeps_its_ai_title_past_a_title_row_without_one(self, title: str) -> None:
        rows = ({'type': 'ai-title', 'aiTitle': title}, {'type': 'custom-title'}, build_reply())

        (session,) = read_lines(encode_lines(*rows)).sessions

        assert session.title == title

    @given(agent_id=folder_names)
    def test_agent_without_meta_has_defaults_and_nothing_untimed_is_recorded(
        self, agent_id: str
    ) -> None:
        subagent = Subagent(agent_id=agent_id, meta=AgentMeta())
        untimed = encode_lines({'type': 'ai-title', 'aiTitle': agent_id})

        (agent,) = READER.read_subagent(encode_lines(build_reply()), ORIGIN, subagent).agents

        assert {agent.agent_type: agent.depth} == {'unknown': 1}
        assert not agent.is_finished
        assert not agent.was_stopped_by_user
        assert len(READER.read_subagent(untimed, ORIGIN, subagent).agents) == 0
        assert len(read_lines(untimed).sessions) == 0
