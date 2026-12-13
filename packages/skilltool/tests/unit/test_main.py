import pytest
from rygentic_skilltool.main import main


def usage_error_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'argv',
        [
            pytest.param((), id='no-command'),
            pytest.param(('tune',), id='no-tune-command'),
            pytest.param(('no-such-command',), id='unknown-command'),
        ],
    )


class TestUsage:
    def read_help(self, capsys: pytest.CaptureFixture[str], *command: str) -> str:
        with pytest.raises(SystemExit) as raised:
            main([*command, '--help'])

        assert raised.value.code == 0
        return capsys.readouterr().out

    def test_help_lists_both_commands(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = self.read_help(capsys)

        assert 'validate' in output
        assert 'tune' in output

    def test_validate_help_shows_its_arguments(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = self.read_help(capsys, 'validate')

        assert 'SKILL_DIR' in output
        assert '--strict' in output

    @usage_error_cases()
    def test_a_missing_or_unknown_command_prints_usage_and_exits_two(
        self, argv: tuple[str, ...], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as raised:
            main(argv)

        assert raised.value.code == 2
        assert 'usage: rygentic-skilltool' in capsys.readouterr().err
