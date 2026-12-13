from typing import TYPE_CHECKING

from packages.skilltool.tests.samples import TRIGGERS
from packages.skilltool.tests.unit.tune.services.runs import (
    LIBRARY,
    create_memory_run,
    sample_skill,
)

if TYPE_CHECKING:
    from packages.skilltool.tests.unit.tune.services.runs import MemoryRun


class TestBeforeTheBaseline:
    def test_the_report_says_judging_is_unfinished(self, started_run: MemoryRun) -> None:
        report = started_run.publishing.report()

        assert 'Baseline judging has not finished yet.' in report
        assert 'None recorded; the subagent judge sees only the tuned skills.' in report

    def test_there_is_nothing_to_apply(self, started_run: MemoryRun) -> None:
        assert started_run.publishing.apply(dry_run=True).changes == ()


class TestAfterTheRun:
    def test_apply_writes_every_changed_description(self, finished_run: MemoryRun) -> None:
        result = finished_run.publishing.apply(dry_run=False)

        assert result.written
        assert result.changes
        assert finished_run.skills.written == {
            change.skill: change.description for change in result.changes
        }

    def test_a_dry_run_writes_nothing(self, finished_run: MemoryRun) -> None:
        result = finished_run.publishing.apply(dry_run=True)

        assert result.changes
        assert not result.written
        assert finished_run.skills.written == {}

    def test_the_report_shows_every_changed_description(self, finished_run: MemoryRun) -> None:
        report = finished_run.publishing.report()

        changes = finished_run.publishing.apply(dry_run=True).changes
        assert all(f'After: {change.description}' in report for change in changes)


class TestLint:
    boards = sample_skill('boards', 'Use for jira boards.')
    tickets = sample_skill('tickets', 'Use for jira tickets.')
    terraform = sample_skill('terraform', 'Plans infrastructure.')

    def test_only_the_descriptions_that_compete_are_reported(self) -> None:
        run = create_memory_run((self.boards, self.tickets, self.terraform), TRIGGERS)

        (collision,) = run.publishing.lint([LIBRARY])

        assert 'boards' in collision
        assert 'tickets' in collision
