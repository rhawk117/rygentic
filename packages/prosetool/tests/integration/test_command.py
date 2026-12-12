import io
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.files import write_files
from rygentic_prosetool.main import main

if TYPE_CHECKING:
    from pathlib import Path

CLUSTER = 'A vibrant, crucial line that serves as a gate.\n'


def unreadable_file_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'name',
        [
            pytest.param('absent.md', id='missing'),
            pytest.param('undecodable.md', id='not-text'),
        ],
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class ScanCli:
    root: Path
    capsys: pytest.CaptureFixture[str]

    def scan(self, *argv: str, stdin: str = '') -> tuple[int, str, str]:
        exit_code = main(('scan', *argv), io.BytesIO(stdin.encode()))
        captured = self.capsys.readouterr()
        return exit_code, captured.out, captured.err

    def locate(self, name: str) -> str:
        return str(self.root.joinpath(name))


@pytest.fixture
def scan_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> ScanCli:
    write_files(tmp_path, {'one.md': CLUSTER, 'two.md': f'{CLUSTER}\n{CLUSTER}'})
    tmp_path.joinpath('undecodable.md').write_bytes(b'\xff\xfe\x00bad')
    return ScanCli(root=tmp_path, capsys=capsys)


class TestReport:
    fields = (
        'source',
        'words',
        'hits_per_1000_words',
        'rule_counts',
        'clusters',
        'hits',
    )

    def test_every_document_is_reported_in_order(self, scan_cli: ScanCli) -> None:
        paths = (scan_cli.locate('two.md'), scan_cli.locate('one.md'))

        exit_code, output, problem = scan_cli.scan(*paths)

        documents = json.loads(output)['documents']
        assert (exit_code, problem) == (0, '')
        assert [document['source'] for document in documents] == list(paths)
        assert [len(document['clusters']) for document in documents] == [2, 1]
        assert tuple(documents[0]) == self.fields

    def test_stdin_is_read_for_a_dash_or_no_path(self, scan_cli: ScanCli) -> None:
        without_path = scan_cli.scan(stdin=CLUSTER)

        assert without_path == scan_cli.scan('-', stdin=CLUSTER)
        assert json.loads(without_path[1])['documents'][0]['source'] == '<stdin>'


class TestExitCode:
    def test_the_limit_counts_the_clusters_of_every_document(self, scan_cli: ScanCli) -> None:
        paths = (scan_cli.locate('one.md'), scan_cli.locate('two.md'))

        assert scan_cli.scan(*paths, '--fail-over', '3')[0] == 0
        assert scan_cli.scan(*paths, '--fail-over', '2')[0] == 1

    def test_a_higher_threshold_finds_no_cluster(self, scan_cli: ScanCli) -> None:
        options = ('--fail-over', '0', '--cluster-threshold')

        assert scan_cli.scan(*options, '3', stdin=CLUSTER)[0] == 1
        assert scan_cli.scan(*options, '4', stdin=CLUSTER)[0] == 0

    @unreadable_file_cases()
    def test_an_unreadable_input_exits_two_without_a_report(
        self, scan_cli: ScanCli, name: str
    ) -> None:
        exit_code, output, problem = scan_cli.scan(scan_cli.locate('one.md'), scan_cli.locate(name))

        assert (exit_code, output) == (2, '')
        assert f'could not read {scan_cli.locate(name)}' in problem
