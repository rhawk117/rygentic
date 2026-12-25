from typing import TYPE_CHECKING

import pytest
from rygentic_usagetool.ingest.rows import RowReader
from rygentic_usagetool.ingest.turns import TurnLog

from packages.usagetool.tests.transcripts import (
    build_prompt,
    build_system,
    build_tool_result,
    encode_lines,
)

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import TurnRecord, TurnTrigger

    from packages.usagetool.tests.transcripts import TranscriptRow

COMMAND = '<command-message>retro</command-message><command-name>/cookbook:retro</command-name>'


def read_turns(*rows: TranscriptRow) -> list[TurnRecord]:
    log = TurnLog(session_id='s1')
    for row in RowReader().read_rows(encode_lines(*rows)):
        log.add_row(row)

    return log.list_turns()


class TestTurnLog:
    def test_each_prompt_id_is_one_numbered_turn(self) -> None:
        turns = read_turns(
            build_prompt('p1', 'hello'),
            build_tool_result(promptId='p1'),
            build_prompt('p2', 'again', seconds=5),
        )

        assert [(turn.turn_id, turn.position, turn.prompt_chars) for turn in turns] == [
            ('p1', 0, 5),
            ('p2', 1, 5),
        ]

    @pytest.mark.parametrize(
        ('fields', 'trigger'),
        [
            pytest.param({}, 'human', id='nothing'),
            pytest.param({'turnOrigin': 'peer'}, 'peer', id='peer'),
            pytest.param({'turnOrigin': 'system'}, 'notification', id='system'),
            pytest.param({'turnOrigin': 'task_notification'}, 'notification', id='task'),
            pytest.param({'turnOrigin': 'sdk'}, 'headless', id='sdk-origin'),
            pytest.param({'origin': {'kind': 'coordinator'}}, 'peer', id='coordinator'),
            pytest.param({'origin': {'kind': 'task-notification'}}, 'notification', id='kind'),
            pytest.param({'entrypoint': 'sdk-cli'}, 'headless', id='entrypoint'),
            pytest.param({'entrypoint': 'sdk-cli', 'turnOrigin': 'human'}, 'human', id='first'),
        ],
    )
    def test_trigger_comes_from_the_origin(
        self, fields: dict[str, object], trigger: TurnTrigger
    ) -> None:
        (turn,) = read_turns(build_prompt('p1', **fields))

        assert turn.trigger == trigger

    def test_a_human_command_is_a_slash_command(self) -> None:
        caveat = build_prompt('p1', '<local-command-caveat>x', isMeta=True)

        (turn,) = read_turns(caveat, build_prompt('p1', COMMAND, seconds=1))

        assert (turn.trigger, turn.command, turn.prompt_chars) == (
            'slash_command',
            'cookbook:retro',
            len(COMMAND),
        )

    def test_a_peer_command_stays_a_peer_turn(self) -> None:
        (turn,) = read_turns(build_prompt('p1', COMMAND, turnOrigin='peer'))

        assert (turn.trigger, turn.command) == ('peer', None)

    def test_turn_duration_closes_only_the_open_turn(self) -> None:
        turns = read_turns(
            build_prompt('p1'),
            build_system('turn_duration', durationMs=1500),
            build_system('turn_duration', durationMs=99),
            build_prompt('p2', seconds=5),
        )

        assert [turn.active_ms for turn in turns] == [1500, None]

    def test_an_interruption_marks_its_turn(self) -> None:
        marker = build_prompt('p9', '[Request interrupted by user]', seconds=1)

        (first, second) = read_turns(build_prompt('p1'), marker, build_prompt('p2', seconds=5))

        assert (first.was_interrupted, second.was_interrupted) == (True, False)
