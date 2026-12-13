from typing import TYPE_CHECKING

from rygentic_skilltool.tune.routing.policy import SessionPolicy
from rygentic_skilltool.tune.routing.transcript import parse_transcript

from packages.skilltool.tests.unit.tune.routing.stream import init_event, result_event, stream_lines

if TYPE_CHECKING:
    from rygentic_skilltool.tune.errors import RoutingFailedError


class TestSessionPolicy:
    team = frozenset({'jira', 'terraform'})
    finished = result_event('success')

    def find_problem(self, stream: str, *, stderr: str = '') -> RoutingFailedError | None:
        policy = SessionPolicy(
            request='any request',
            team=self.team,
            transcript=parse_transcript(stream),
            stderr=stderr,
        )
        return policy.get_session_problem()

    def test_a_finished_session_that_listed_the_team_has_no_problem(self) -> None:
        stream = stream_lines(init_event('terraform', 'jira', 'debug'), self.finished)

        assert self.find_problem(stream) is None

    def test_a_skill_claude_did_not_list_is_named(self) -> None:
        problem = self.find_problem(stream_lines(init_event('jira'), self.finished))

        assert problem is not None
        assert problem.detail == 'staged skills were not listed: terraform'

    def test_a_session_without_a_result_is_explained_by_the_last_error_line(self) -> None:
        problem = self.find_problem('', stderr='warning\nnot logged in\n\n')

        assert problem is not None
        assert problem.detail == 'not logged in'
