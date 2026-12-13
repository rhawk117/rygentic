from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.tune.domain.values import Judge, Stage
from rygentic_skilltool.tune.schemas import StatusSummary

from packages.skilltool.tests.integration.tune.fake_claude import FakeBehavior
from packages.skilltool.tests.integration.tune.launchers import write_fake_claude
from packages.skilltool.tests.samples import REQUESTS

if TYPE_CHECKING:
    from pathlib import Path

    from packages.skilltool.tests.integration.tune.tuning_cli import HostAgent, TuningCli


@pytest.fixture
def routed_cli(tuning_cli: TuningCli) -> TuningCli:
    assert tuning_cli.init(Judge.CLAUDE_CODE).exit_code == 0
    return tuning_cli


@pytest.fixture
def crashing_claude(tmp_path: Path) -> Path:
    return write_fake_claude(tmp_path.joinpath('crashing'), FakeBehavior(crash_on='haiku'))


class TestRoute:
    def test_a_routed_run_improves_validation(
        self, routed_cli: TuningCli, host_agent: HostAgent
    ) -> None:
        host_agent.finish()

        status = routed_cli.decoded(StatusSummary, 'status')
        assert status.baseline is not None
        assert status.current is not None
        assert status.current.validation > status.baseline.validation

    def test_the_report_lists_the_competing_skills(
        self, routed_cli: TuningCli, host_agent: HostAgent
    ) -> None:
        host_agent.route()

        report = routed_cli.output('report')
        assert '## Competing skills' in report
        assert 'code-review' in report

    def test_routing_again_after_a_crash_finishes_the_judging(
        self, routed_cli: TuningCli, host_agent: HostAgent, crashing_claude: Path
    ) -> None:
        crashed = routed_cli.run('route', '--claude', str(crashing_claude))
        kept = routed_cli.saved_state().in_progress.verdicts
        host_agent.route()

        baseline = routed_cli.saved_state().history.baseline
        assert crashed.exit_code == 1
        assert 'simulated crash' in crashed.problem
        assert baseline is not None
        assert baseline.verdicts.items() >= kept.items()
        assert len(baseline.verdicts) == len(REQUESTS)

    def test_routing_outside_judging_is_refused(
        self, routed_cli: TuningCli, host_agent: HostAgent, fake_claude: Path
    ) -> None:
        host_agent.route()

        result = routed_cli.run('route', '--claude', str(fake_claude))

        assert result.exit_code == 1
        assert routed_cli.saved_state().stage is Stage.PROPOSING
