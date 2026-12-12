import io
import json
from pathlib import Path
from typing import get_args

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_hooks.claude import HookEvent
from rygentic_hooks.main import create_hook_router, main

ADDED_SUPPRESSION = json.dumps({
    'hook_event_name': 'PreToolUse',
    'tool_name': 'Edit',
    'tool_input': {'file_path': '/a.py', 'old_string': 'x', 'new_string': 'x  # noqa'},
})


def bad_argument_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'argv',
        [
            pytest.param([], id='no-event'),
            pytest.param(['SessionStart'], id='unhandled-event'),
            pytest.param(['Stop', 'Stop'], id='extra-argument'),
        ],
    )


def is_malformed(body: bytes) -> bool:
    try:
        json.loads(body)
    except ValueError:
        return True

    return False


@pytest.fixture
def suppression_on_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    body = io.BytesIO(ADDED_SUPPRESSION.encode())
    monkeypatch.setattr('sys.stdin', io.TextIOWrapper(body, encoding='utf-8'))


class TestMain:
    events = st.sampled_from(get_args(HookEvent.__value__))
    malformed_bodies = st.binary().filter(is_malformed)

    @pytest.mark.usefixtures('suppression_on_stdin')
    def test_a_response_is_written_as_json(self, capfdbinary: pytest.CaptureFixture[bytes]) -> None:
        assert main(['PreToolUse']) == 0
        response = json.loads(capfdbinary.readouterr().out)
        assert response['hookSpecificOutput']['permissionDecision'] == 'ask'

    @pytest.mark.usefixtures('suppression_on_stdin')
    def test_a_payload_for_another_event_fails_without_blocking(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(['Stop']) == 1
        assert 'PreToolUse' in capsys.readouterr().err

    @bad_argument_cases()
    def test_bad_arguments_fail_without_blocking(
        self, argv: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(argv) == 1
        assert capsys.readouterr().err.startswith('rygentic-hooks: ')

    @given(event=events, body=malformed_bodies)
    async def test_malformed_input_is_always_a_decode_error(
        self, event: HookEvent, body: bytes
    ) -> None:
        with pytest.raises(msgspec.DecodeError):
            await create_hook_router(Path()).dispatch(event, body)
