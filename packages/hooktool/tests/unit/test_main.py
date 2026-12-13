import pytest
from rygentic_hooktool.main import main


def usage_error_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'argv',
        [
            pytest.param((), id='no-command'),
            pytest.param(('validate',), id='no-hooks-file'),
            pytest.param(('test', 'hook.py'), id='no-payload'),
            pytest.param(('test', 'a.py', 'b.json', '--expect-field', '=x'), id='empty-field-key'),
        ],
    )


class TestUsage:
    test_options = (
        '--expect-exit',
        '--expect-field',
        '--expect-silent',
        '--malformed',
        '--timeout',
    )

    def read_help(self, capsys: pytest.CaptureFixture[str], *command: str) -> str:
        with pytest.raises(SystemExit) as raised:
            main([*command, '--help'])

        assert raised.value.code == 0
        return capsys.readouterr().out

    def test_validate_help_shows_its_arguments(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = self.read_help(capsys, 'validate')

        assert 'HOOKS_FILE' in output
        assert '--strict' in output

    def test_test_help_shows_every_option(self, capsys: pytest.CaptureFixture[str]) -> None:
        output = self.read_help(capsys, 'test')

        assert [option for option in self.test_options if option not in output] == []

    @usage_error_cases()
    def test_an_incomplete_command_prints_usage_and_exits_two(
        self, argv: tuple[str, ...], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as raised:
            main(argv)

        assert raised.value.code == 2
        assert 'usage: rygentic-hooktool' in capsys.readouterr().err
