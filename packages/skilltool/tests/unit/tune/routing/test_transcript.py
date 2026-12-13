from rygentic_skilltool.tune.routing.transcript import parse_transcript

from packages.skilltool.tests.unit.tune.routing.stream import (
    init_event,
    result_event,
    stream_lines,
    tool_call,
)


class TestParseTranscript:
    team = frozenset({'jira', 'pysymbols'})
    session = stream_lines(
        init_event('jira', 'pysymbols'),
        {'type': 'stream_event'},
        tool_call('Skill', skill='jira'),
        tool_call('Skill', skill='security-review'),
        tool_call('Read', path='x'),
        result_event('error_max_turns', is_error=True),
    )

    def test_only_calls_to_team_skills_count_as_loaded(self) -> None:
        assert parse_transcript(self.session).loaded_skills(self.team) == {'jira'}

    def test_a_session_stopped_after_its_one_turn_is_finished(self) -> None:
        assert parse_transcript(self.session).is_finished

    def test_a_stream_without_a_result_is_not_finished(self) -> None:
        assert not parse_transcript('warning: something on stdout\n').is_finished

    def test_a_success_that_reports_an_error_is_not_finished(self) -> None:
        failed = result_event('success', is_error=True, result='Invalid API key')

        transcript = parse_transcript(stream_lines(failed))

        assert not transcript.is_finished
        assert transcript.failure_detail == 'Invalid API key'

    def test_a_failure_without_a_message_is_described_by_its_subtype(self) -> None:
        failed = result_event('error_during_execution')

        assert parse_transcript(stream_lines(failed)).failure_detail == 'error_during_execution'

    def test_a_skill_argument_that_is_not_text_is_not_a_call(self) -> None:
        call = tool_call('Skill', skill={'nested': True})

        assert parse_transcript(stream_lines(call)).invoked == ()
