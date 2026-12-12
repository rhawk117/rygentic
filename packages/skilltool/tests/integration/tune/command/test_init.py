from typing import TYPE_CHECKING

import msgspec
import pytest
from rygentic_skilltool.tune.domain.values import Judge

if TYPE_CHECKING:
    from packages.skilltool.tests.integration.tune.tuning_cli import TuningCli


@pytest.fixture
def started_cli(tuning_cli: TuningCli) -> TuningCli:
    assert tuning_cli.init(Judge.SUBAGENT).exit_code == 0
    return tuning_cli


class TestInit:
    def assert_refused(self, cli: TuningCli, reason: str, *options: str) -> None:
        result = cli.init(Judge.SUBAGENT, *options)

        assert result.exit_code == 1
        assert reason in result.problem
        assert not cli.state_file.exists()

    def test_an_existing_run_is_kept(self, started_cli: TuningCli) -> None:
        before = started_cli.saved_state()

        result = started_cli.init(Judge.SUBAGENT)

        assert result.exit_code == 1
        assert '--force' in result.problem
        assert started_cli.saved_state() == before

    def test_a_skill_name_that_is_a_path_is_refused(self, tuning_cli: TuningCli) -> None:
        tuning_cli.library.write_skill('jira', 'name: ../jira\ndescription: Use for Jira.\n')

        self.assert_refused(tuning_cli, 'lowercase')

    def test_a_broken_trigger_set_is_refused(self, tuning_cli: TuningCli) -> None:
        tuning_cli.library.triggers_file.write_text('- request: [unclosed\n', encoding='utf-8')

        self.assert_refused(tuning_cli, 'not a valid trigger set')

    def test_a_timeout_of_zero_is_refused(self, tuning_cli: TuningCli) -> None:
        self.assert_refused(tuning_cli, '--timeout must be positive', '--timeout', '0')


class TestStateFile:
    def test_a_run_saved_by_another_version_is_refused(self, tuning_cli: TuningCli) -> None:
        old_state = msgspec.json.encode({'run_id': 'old', 'stage': 'done'})
        tuning_cli.state_file.write_bytes(old_state)

        result = tuning_cli.run('status')

        assert result.exit_code == 1
        assert 'another version' in result.problem
