from pathlib import Path

from rygentic_skilltool.tune.routing.transcript import parse_transcript

CAPTURED_SESSION = Path(__file__).with_name('claude-2.1.296-skill-route.jsonl')


class TestCapturedSession:
    def test_the_loaded_skill_of_a_real_session_is_read(self) -> None:
        transcript = parse_transcript(CAPTURED_SESSION.read_text(encoding='utf-8'))

        assert transcript.invoked == ('zebra-facts',)
        assert transcript.listed >= {'zebra-facts', 'code-review'}
        assert transcript.is_finished
