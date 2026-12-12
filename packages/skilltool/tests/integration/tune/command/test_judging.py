from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.tune.domain.values import Judge
from rygentic_skilltool.tune.library.repository import read_skill
from rygentic_skilltool.tune.schemas import ApplyResult, StatusSummary

from packages.skilltool.tests.samples import REQUESTS

if TYPE_CHECKING:
    from packages.skilltool.tests.agent import ScriptedAgent
    from packages.skilltool.tests.integration.tune.tuning_cli import HostAgent, TuningCli


@pytest.fixture
def started_cli(tuning_cli: TuningCli) -> TuningCli:
    assert tuning_cli.init(Judge.SUBAGENT, '--batch-size', '5').exit_code == 0
    return tuning_cli


@pytest.fixture
def finished_cli(started_cli: TuningCli, host_agent: HostAgent) -> TuningCli:
    host_agent.finish()
    return started_cli


def read_descriptions(cli: TuningCli) -> dict[str, str]:
    skills = map(read_skill, cli.library.skills_dir.glob('*/SKILL.md'))
    return {skill.name: skill.description for skill in skills}


class TestFinishedRun:
    def test_the_status_shows_an_improvement(self, finished_cli: TuningCli) -> None:
        status = finished_cli.decoded(StatusSummary, 'status')

        assert status.baseline is not None
        assert status.current is not None
        assert status.current.validation > status.baseline.validation

    def test_apply_writes_the_tuned_descriptions(self, finished_cli: TuningCli) -> None:
        before = read_descriptions(finished_cli)

        result = finished_cli.decoded(ApplyResult, 'apply')

        tuned = {change.skill: change.description for change in result.changes}
        assert tuned
        assert read_descriptions(finished_cli) == {**before, **tuned}

    def test_a_dry_run_leaves_the_files_alone(self, finished_cli: TuningCli) -> None:
        before = read_descriptions(finished_cli)

        result = finished_cli.decoded(ApplyResult, 'apply', '--dry-run')

        assert result.changes
        assert read_descriptions(finished_cli) == before


class TestUnfinishedRun:
    def test_there_is_a_report_but_nothing_to_apply(self, started_cli: TuningCli) -> None:
        report = started_cli.output('report')
        result = started_cli.decoded(ApplyResult, 'apply', '--dry-run')

        assert 'Baseline judging has not finished yet.' in report
        assert result == ApplyResult(written=False, changes=())

    def test_the_printed_work_shows_no_request(self, started_cli: TuningCli) -> None:
        printed = started_cli.output('next')

        assert not [request for request, _ in REQUESTS if request in printed]


class TestSubmit:
    def test_answers_submitted_at_once_are_all_kept(
        self, started_cli: TuningCli, scripted_agent: ScriptedAgent
    ) -> None:
        submissions = [
            started_cli.submission(packet.packet_id, scripted_agent.judge(packet))
            for packet in started_cli.judge_packets()
        ]

        with ThreadPoolExecutor(max_workers=len(submissions)) as pool:
            submitted = [pool.submit(started_cli.start, *each) for each in submissions]

        baseline = started_cli.saved_state().history.baseline
        assert len(submissions) > 1
        assert [each.result() for each in submitted] == [0] * len(submissions)
        assert baseline is not None
        assert len(baseline.verdicts) == len(REQUESTS)

    def test_an_answer_to_a_replaced_run_is_refused(
        self, started_cli: TuningCli, scripted_agent: ScriptedAgent
    ) -> None:
        stale = started_cli.judge_packets()[0]
        started_cli.init(Judge.SUBAGENT, '--force')
        started_cli.judge_packets()

        result = started_cli.run(
            *started_cli.submission(stale.packet_id, scripted_agent.judge(stale))
        )

        assert result.exit_code == 1

    def test_an_answer_of_the_wrong_shape_is_refused(self, started_cli: TuningCli) -> None:
        packet = started_cli.judge_packets()[0]

        result = started_cli.run(*started_cli.submission(packet.packet_id, {'q1': 'not a list'}))

        assert result.exit_code == 1
        assert 'wrong shape' in result.problem
