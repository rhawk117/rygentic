import pytest
from rygentic_agenttool.main import main


def usage_error_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'argv',
        [
            pytest.param((), id='no-command'),
            pytest.param(('validate',), id='no-file'),
            pytest.param(('no-such-command',), id='unknown-command'),
        ],
    )


class TestUsage:
    def test_validate_help_shows_its_arguments(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit) as raised:
            main(['validate', '--help'])

        output = capsys.readouterr().out
        assert raised.value.code == 0
        assert 'FILE' in output
        assert '--strict' in output

    @usage_error_cases()
    def test_an_incomplete_command_prints_usage_and_exits_two(
        self, argv: tuple[str, ...], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as raised:
            main(argv)

        assert raised.value.code == 2
        assert 'usage: rygentic-agenttool' in capsys.readouterr().err
