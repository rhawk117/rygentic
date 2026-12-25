import pytest
from rygentic_prosetool.main import main


def usage_error_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'argv',
        [
            pytest.param((), id='no-command'),
            pytest.param(('scan', '--fail-over', '-1'), id='negative-limit'),
            pytest.param(('scan', '--cluster-threshold', 'x'), id='threshold-that-is-no-number'),
            pytest.param(('scan', '--forbid', 'P99'), id='rule-that-does-not-exist'),
            pytest.param(('compare', 'one.md'), id='comparison-without-a-rewrite'),
        ],
    )


class TestUsage:
    def test_scan_help_shows_its_arguments(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit) as raised:
            main(['scan', '--help'])

        output = capsys.readouterr().out
        assert raised.value.code == 0
        assert 'PATH' in output
        assert '--cluster-threshold' in output
        assert '--fail-over' in output
        assert '--forbid' in output

    @usage_error_cases()
    def test_a_wrong_command_prints_usage_and_exits_two(
        self, argv: tuple[str, ...], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as raised:
            main(argv)

        assert raised.value.code == 2
        assert 'usage: rygentic-prosetool' in capsys.readouterr().err
