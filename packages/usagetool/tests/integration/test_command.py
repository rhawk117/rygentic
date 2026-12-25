import json
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest
from rygentic_usagetool.main import main

from packages.usagetool.tests.fakes import lock_transcript
from packages.usagetool.tests.transcripts import (
    build_prompt,
    build_reply,
    build_tool_result,
    build_tool_use,
    write_transcript,
)

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

    from _pytest.mark import ParameterSet

    from packages.usagetool.tests.fakes import Lock

PERIOD = ('--since', '2026-03-01', '--until', '2026-03-03')
SCOPE = ('--all', *PERIOD)


@dataclass(slots=True, kw_only=True, frozen=True)
class CannotRun:
    name: str
    argv: tuple[str, ...]
    problem: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def cannot_run_cases() -> pytest.MarkDecorator:
    cases = (
        CannotRun(name='report-before-collect', argv=('report', *SCOPE), problem='run collect'),
        CannotRun(
            name='aggregate-before-collect',
            argv=('aggregate', *SCOPE, '--metric', 'calls'),
            problem='run collect',
        ),
        CannotRun(
            name='rejected-query', argv=('query', 'select * from nowhere'), problem='rejected'
        ),
    )
    return pytest.mark.parametrize('cannot_run', [case.param for case in cases])


@dataclass(slots=True, kw_only=True, frozen=True)
class LockedCollect:
    name: str
    lock: Lock
    scope: tuple[str, ...]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def locked_collect_cases() -> pytest.MarkDecorator:
    repository = ('--repo', '/work/app', *PERIOD)
    regression = (pytest.mark.regression,)
    cases = (
        LockedCollect(
            name='unopenable-repository', lock='unopenable', scope=repository, marks=regression
        ),
        LockedCollect(name='unopenable-all', lock='unopenable', scope=SCOPE),
        LockedCollect(
            name='unenterable-repository', lock='unenterable', scope=repository, marks=regression
        ),
        LockedCollect(name='unenterable-all', lock='unenterable', scope=SCOPE, marks=regression),
    )
    return pytest.mark.parametrize('locked_collect', [case.param for case in cases], indirect=True)


def scopes_lock_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'locked_transcript',
        [
            pytest.param('unopenable', id='unopenable'),
            pytest.param('unenterable', id='unenterable', marks=pytest.mark.regression),
        ],
        indirect=True,
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class UsageCli:
    config_dir: Path
    store: Path
    capsys: pytest.CaptureFixture[str]

    @property
    def transcript(self) -> Path:
        return self.config_dir.joinpath('projects', 'app', 's1.jsonl')

    def run(self, *argv: str) -> tuple[int, str, str]:
        exit_code = main(argv, {'CLAUDE_CONFIG_DIR': str(self.config_dir)})
        captured = self.capsys.readouterr()
        return exit_code, captured.out, captured.err

    def run_with_store(self, command: str, *argv: str) -> tuple[int, str, str]:
        return self.run(command, '--store', str(self.store), *argv)

    def read_document(self, command: str, *argv: str) -> Any:
        exit_code, output, problem = self.run_with_store(command, *argv)
        assert (exit_code, problem) == (0, '')
        return json.loads(output)


@pytest.fixture
def usage_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> UsageCli:
    config_dir = tmp_path.joinpath('config')
    write_transcript(
        config_dir.joinpath('projects', 'app', 's1.jsonl'),
        build_prompt('p1'),
        build_tool_use('Bash', {'command': 'git status'}),
        build_tool_result(),
        build_reply('m2', seconds=3),
    )
    return UsageCli(config_dir=config_dir, store=tmp_path.joinpath('store'), capsys=capsys)


@pytest.fixture
def locked_collect(request: pytest.FixtureRequest, usage_cli: UsageCli) -> Generator[LockedCollect]:
    collect: LockedCollect = request.param
    with lock_transcript(usage_cli.transcript, collect.lock):
        yield collect


@pytest.fixture
def locked_transcript(request: pytest.FixtureRequest, usage_cli: UsageCli) -> Generator[None]:
    with lock_transcript(usage_cli.transcript, request.param):
        yield


class TestLockedTranscript:
    @locked_collect_cases()
    def test_collect_lists_it_as_unreadable(
        self, usage_cli: UsageCli, locked_collect: LockedCollect
    ) -> None:
        exit_code, output, _ = usage_cli.run_with_store('collect', *locked_collect.scope)

        assert exit_code == 1
        unreadable = [source['source_id'] for source in json.loads(output)['unreadable']]
        assert unreadable == [str(usage_cli.transcript)]

    @scopes_lock_cases()
    @pytest.mark.usefixtures('locked_transcript')
    def test_scopes_still_runs(self, usage_cli: UsageCli) -> None:
        exit_code, _, problem = usage_cli.run('scopes')

        assert (exit_code, problem) == (0, '')


class TestCommands:
    def test_the_repositories_are_listed(self, usage_cli: UsageCli) -> None:
        exit_code, output, _ = usage_cli.run('scopes')

        assert exit_code == 0
        assert [found['repository'] for found in json.loads(output)] == ['/work/app']

    def test_what_is_collected_can_be_aggregated(self, usage_cli: UsageCli) -> None:
        collected = usage_cli.read_document('collect', *SCOPE)

        rows = usage_cli.read_document(
            'aggregate', *SCOPE, '--metric', 'calls', '--by', 'program', '--where', 'tool=Bash'
        )

        assert collected['sources'][0]['added'] == 1
        assert rows == [{'program': 'git', 'calls': 1}]

    def test_times_are_in_utc(self, usage_cli: UsageCli) -> None:
        usage_cli.read_document('collect', *SCOPE)

        report = usage_cli.read_document('report', *SCOPE)
        rows = usage_cli.read_document('query', 'select started_at from sessions')

        assert report['coverage']['first_at'] == '2026-03-02T12:00:00Z'
        assert rows == [{'started_at': '2026-03-02T12:00:00Z'}]

    def test_an_excerpt_shows_the_entry(self, usage_cli: UsageCli) -> None:
        exit_code, output, _ = usage_cli.run('excerpt', '--session', 's1', '--entry', 'user-0')

        assert exit_code == 0
        assert json.loads(output)['entries'][0]['is_target'] is True

    def test_collect_reads_the_previous_period(self, usage_cli: UsageCli) -> None:
        collected = usage_cli.read_document(
            'collect', '--all', '--since', '2026-03-03', '--until', '2026-03-04'
        )

        assert collected['sources'][0]['added'] == 1

    def test_an_unreadable_source_exits_one(self, usage_cli: UsageCli) -> None:
        subagents = usage_cli.config_dir.joinpath('projects', 'app', 's1', 'subagents')
        write_transcript(subagents.joinpath('agent-a1.jsonl'), build_prompt('p1'))
        subagents.joinpath('agent-a1.meta.json').write_text('{', encoding='utf-8')

        exit_code, output, _ = usage_cli.run_with_store('collect', *SCOPE)

        assert exit_code == 1
        assert len(json.loads(output)['unreadable']) == 1


@pytest.fixture
def linked_worktree(usage_cli: UsageCli) -> Path:
    root = usage_cli.config_dir.parent
    git_dir = root.joinpath('app', '.git', 'worktrees', 'side')
    git_dir.mkdir(parents=True)
    worktree = root.joinpath('side')
    worktree.mkdir()
    worktree.joinpath('.git').write_text(f'gitdir: {git_dir}\n', encoding='utf-8')
    transcript = usage_cli.transcript.with_name('s2.jsonl')
    write_transcript(transcript, build_prompt('p2', cwd=str(worktree)))
    return worktree


@pytest.fixture
def collected_two(usage_cli: UsageCli) -> UsageCli:
    write_transcript(usage_cli.transcript.with_name('s2.jsonl'), build_prompt('p2'))
    usage_cli.read_document('collect', *SCOPE)
    return usage_cli


class TestCollectAgain:
    @pytest.mark.regression
    def test_a_session_of_a_removed_worktree_keeps_its_transcript(
        self, usage_cli: UsageCli, linked_worktree: Path
    ) -> None:
        scope = ('--repo', str(linked_worktree.with_name('app')), *PERIOD)
        usage_cli.read_document('collect', *scope)
        shutil.rmtree(linked_worktree)

        usage_cli.read_document('collect', *scope)

        rows = usage_cli.read_document(
            'query', 'select session_id, has_transcript from sessions order by session_id'
        )
        assert rows == [{'session_id': 's2', 'has_transcript': True}]

    @pytest.mark.regression
    def test_a_changed_and_a_deleted_source_are_one_write(self, collected_two: UsageCli) -> None:
        manifest = collected_two.store.joinpath('manifest.json')
        before = json.loads(manifest.read_bytes())['generation']
        write_transcript(collected_two.transcript, build_prompt('p3'))
        collected_two.transcript.with_name('s2.jsonl').unlink()

        collected_two.read_document('collect', *SCOPE)

        assert json.loads(manifest.read_bytes())['generation'] == before + 1


class TestCannotRun:
    @cannot_run_cases()
    def test_a_problem_is_one_line_and_exits_two(
        self, usage_cli: UsageCli, cannot_run: CannotRun
    ) -> None:
        exit_code, output, error = usage_cli.run_with_store(*cannot_run.argv)

        assert (exit_code, output) == (2, '')
        assert error.startswith('error: ')
        assert cannot_run.problem in error
        assert error.count('\n') == 1

    def test_cost_cannot_be_split_by_tool(self, usage_cli: UsageCli) -> None:
        usage_cli.read_document('collect', *SCOPE)

        exit_code, _, error = usage_cli.run_with_store(
            'aggregate', *SCOPE, '--metric', 'cost_usd', '--by', 'tool'
        )

        assert exit_code == 2
        assert 'no dimension tool' in error
