import asyncio
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.tune.domain.values import RoutingOptions
from rygentic_skilltool.tune.errors import RouterUnavailableError
from rygentic_skilltool.tune.library.repository import FileSkillRepository
from rygentic_skilltool.tune.routing.router import ClaudeCodeRouterFactory
from rygentic_skilltool.tune.routing.session import HEADLESS_FLAGS, SessionRunner

from packages.skilltool.tests.integration.tune.fake_claude import (
    EXIT_REFUSED,
    REQUIRED_FLAGS,
    FakeBehavior,
)
from packages.skilltool.tests.integration.tune.launchers import write_fake_claude, write_launcher

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.values import Skill
    from rygentic_skilltool.tune.routing.router import RoutedBatch

    from packages.skilltool.tests.integration.tune.library_files import LibraryFiles


def any_files_in(directory: Path) -> bool:
    return any(directory.iterdir())


def is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False

    return True


@dataclass(slots=True, kw_only=True, frozen=True)
class RoutingLab:
    skills: tuple[Skill, ...]
    launcher: Path
    session_log: Path

    async def route(
        self,
        requests: tuple[str, ...],
        *,
        options: RoutingOptions | None = None,
        tuned: dict[str, str] | None = None,
    ) -> RoutedBatch:
        factory = ClaudeCodeRouterFactory(executable=str(self.launcher))
        router = factory.build(self.skills, options or RoutingOptions())
        descriptions = {skill.name: skill.description for skill in self.skills}
        return await router.route(
            {**descriptions, **(tuned or {})},
            {f'q{index}': request for index, request in enumerate(requests, start=1)},
        )

    async def route_with(
        self, behavior: FakeBehavior, requests: tuple[str, ...], options: RoutingOptions
    ) -> RoutedBatch:
        write_fake_claude(self.launcher, behavior)
        return await self.route(requests, options=options)

    def logged_requests(self) -> list[str]:
        return [path.read_text(encoding='utf-8') for path in self.session_log.iterdir()]

    def logged_pids(self) -> list[int]:
        return [int(path.name) for path in self.session_log.iterdir()]

    def sources(self) -> dict[str, bytes]:
        return {skill.name: Path(skill.path).read_bytes() for skill in self.skills}


@pytest.fixture
def routing_lab(tmp_path: Path, library_files: LibraryFiles) -> RoutingLab:
    session_log = tmp_path.joinpath('sessions')
    session_log.mkdir()
    behavior = FakeBehavior(session_log=str(session_log))
    return RoutingLab(
        skills=FileSkillRepository().discover([library_files.skills_dir]),
        launcher=write_fake_claude(tmp_path.joinpath('claude'), behavior),
        session_log=session_log,
    )


@pytest.fixture
def scratch_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    scratch = tmp_path.joinpath('scratch')
    scratch.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(scratch))
    return scratch


class TestRoute:
    requests = ('move the sprint ticket', 'who calls parse_config')

    async def test_the_candidate_descriptions_decide_what_loads(
        self, routing_lab: RoutingLab
    ) -> None:
        tuned = {'jira': 'Use for sprint tickets.'}

        before = await routing_lab.route(self.requests)
        after = await routing_lab.route(self.requests, tuned=tuned)

        assert before.verdicts == {'q1': frozenset(), 'q2': frozenset()}
        assert after.verdicts == {'q1': {'jira'}, 'q2': frozenset()}

    async def test_listed_skills_outside_the_team_are_competitors(
        self, routing_lab: RoutingLab
    ) -> None:
        batch = await routing_lab.route(self.requests)

        assert batch.competitors == {'code-review', 'debug'}

    async def test_the_skill_files_are_never_touched(self, routing_lab: RoutingLab) -> None:
        before = routing_lab.sources()

        await routing_lab.route(self.requests, tuned={'jira': 'Use for everything.'})

        assert routing_lab.sources() == before

    async def test_a_request_that_looks_like_a_flag_is_sent_as_text(
        self, routing_lab: RoutingLab
    ) -> None:
        request = '--force push went wrong'

        batch = await routing_lab.route((request,))

        assert batch.verdicts == {'q1': frozenset()}
        assert routing_lab.logged_requests() == [request]

    async def test_the_stub_project_is_removed_afterwards(
        self, routing_lab: RoutingLab, scratch_dir: Path
    ) -> None:
        await routing_lab.route(self.requests)

        assert not any_files_in(scratch_dir)

    def test_a_missing_executable_is_refused_before_routing(self) -> None:
        factory = ClaudeCodeRouterFactory(executable='/nonexistent/claude')

        with pytest.raises(RouterUnavailableError):
            factory.build((), RoutingOptions())


class TestFailure:
    one_at_a_time = RoutingOptions(concurrency=1)
    together = RoutingOptions()

    def assert_failed(self, batch: RoutedBatch, detail: str) -> None:
        assert batch.failure is not None
        assert detail in str(batch.failure)

    @pytest.mark.regression
    async def test_sessions_finished_before_a_failure_keep_their_verdicts(
        self, routing_lab: RoutingLab
    ) -> None:
        requests = ('plan the infrastructure', 'the time in tokyo', 'python questions')

        batch = await routing_lab.route_with(
            FakeBehavior(crash_on='tokyo'), requests, self.one_at_a_time
        )

        self.assert_failed(batch, 'simulated crash')
        assert batch.verdicts == {'q1': {'terraform'}}

    async def test_a_hung_session_is_stopped_and_reported(self, routing_lab: RoutingLab) -> None:
        impatient = RoutingOptions(timeout_seconds=0.5)

        batch = await routing_lab.route_with(
            FakeBehavior(hang_on='stuck'), ('a stuck request',), impatient
        )

        self.assert_failed(batch, 'timed out')

    async def test_a_sign_in_error_is_reported_in_claudes_own_words(
        self, routing_lab: RoutingLab
    ) -> None:
        batch = await routing_lab.route_with(
            FakeBehavior(signed_out=True), ('anything',), self.together
        )

        self.assert_failed(batch, 'Invalid API key')

    async def test_a_session_that_does_not_list_the_staged_skills_fails(
        self, routing_lab: RoutingLab
    ) -> None:
        batch = await routing_lab.route_with(
            FakeBehavior(lists_staged_skills=False), ('anything',), self.together
        )

        self.assert_failed(batch, 'staged skills were not listed')

    async def test_output_that_is_not_json_is_reported(self, routing_lab: RoutingLab) -> None:
        write_launcher(routing_lab.launcher, 'echo "{not json"')

        batch = await routing_lab.route(('anything',))

        self.assert_failed(batch, 'unreadable output')

    async def test_a_failure_stops_the_sessions_still_running(
        self, routing_lab: RoutingLab
    ) -> None:
        behavior = FakeBehavior(
            crash_on='crash', hang_on='stuck', session_log=str(routing_lab.session_log)
        )

        batch = await routing_lab.route_with(
            behavior, ('stuck one', 'stuck two', 'crash now'), self.together
        )

        self.assert_failed(batch, 'simulated crash')
        assert not any(map(is_alive, routing_lab.logged_pids()))


class TestCommand:
    def test_the_fake_requires_every_flag_a_session_passes(self) -> None:
        assert set(HEADLESS_FLAGS) == REQUIRED_FLAGS

    def test_a_chosen_model_is_passed_on(self) -> None:
        runner = SessionRunner(executable='claude', options=RoutingOptions(model='opus'))

        assert runner.command == ('claude', *HEADLESS_FLAGS, '--model', 'opus')

    async def test_the_fake_refuses_a_session_without_a_required_flag(
        self, routing_lab: RoutingLab
    ) -> None:
        process = await asyncio.create_subprocess_exec(
            routing_lab.launcher, *HEADLESS_FLAGS[:-1], stdin=asyncio.subprocess.DEVNULL
        )

        assert await process.wait() == EXIT_REFUSED
