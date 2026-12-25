import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.main import find_config_dir, main


def usage_error_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'argv',
        [
            pytest.param((), id='no-command'),
            pytest.param(('collect', '--all'), id='collect-without-store'),
            pytest.param(('collect', '--store', 's'), id='collect-without-scope'),
            pytest.param(('report', '--store', 's', '--all', '--repo', '.'), id='two-scopes'),
            pytest.param(('aggregate', '--all', '--metric', 'calls'), id='aggregate-without-store'),
            pytest.param(('aggregate', '--store', 's', '--all'), id='aggregate-without-metric'),
            pytest.param(('aggregate', '--store', 's', '--metric', 'calls'), id='no-scope'),
            pytest.param(('query', '--store', 's', 'select 1', '--limit', 'x'), id='bad-limit'),
            pytest.param(('excerpt', '--session', 's1'), id='excerpt-without-entry'),
        ],
    )


class TestUsage:
    @usage_error_cases()
    def test_a_wrong_command_prints_usage_and_exits_two(
        self, argv: tuple[str, ...], capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as raised:
            main(argv, {})

        captured = capsys.readouterr()
        assert raised.value.code == 2
        assert captured.out == ''
        assert 'usage: rygentic-usagetool' in captured.err

    def test_the_metrics_are_listed_without_a_store(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        exit_code = main(('aggregate', '--list'), {})

        listed = json.loads(capsys.readouterr().out)
        assert exit_code == 0
        assert tuple(listed[0]) == ('name', 'unit', 'better', 'dimensions')


class TestConfigDir:
    folders = st.from_regex(r'/[a-z]{1,8}', fullmatch=True)

    @given(folder=folders)
    def test_the_environment_names_the_folder(self, folder: str) -> None:
        assert find_config_dir({'CLAUDE_CONFIG_DIR': folder}) == Path(folder)

    def test_an_empty_value_means_the_home_folder(self) -> None:
        assert find_config_dir({'CLAUDE_CONFIG_DIR': ''}).name == '.claude'
