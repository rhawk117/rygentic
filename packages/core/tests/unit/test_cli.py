from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_core.cli import report_check
from rygentic_core.errors import UnreadableReportError
from rygentic_core.findings import Verdict, error, warning

if TYPE_CHECKING:
    from rygentic_core.cli import TargetCheck
    from rygentic_core.errors import CannotCheckError


@dataclass(slots=True, kw_only=True, frozen=True)
class FinishedCheck:
    verdict: Verdict

    def run(self) -> Verdict:
        return self.verdict


@dataclass(slots=True, kw_only=True, frozen=True)
class ImpossibleCheck:
    problem: CannotCheckError

    def run(self) -> Verdict:
        raise self.problem


def verdict_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'verdict',
        [
            pytest.param(Verdict(label='demo', findings=()), id='clean'),
            pytest.param(Verdict(label='demo', findings=(warning('a'),)), id='warning'),
            pytest.param(Verdict(label='demo', findings=(error('a'),)), id='error'),
        ],
    )


class TestReportCheck:
    problem = UnreadableReportError(reason='not JSON')

    @verdict_cases()
    def test_a_verdict_is_printed_and_gives_the_exit_code(
        self, verdict: Verdict, capsys: pytest.CaptureFixture[str]
    ) -> None:
        check: TargetCheck = FinishedCheck(verdict=verdict)

        assert report_check(check) == verdict.exit_code
        assert capsys.readouterr() == (f'{verdict.render()}\n', '')

    def test_a_target_that_cannot_be_checked_gets_no_verdict(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        check: TargetCheck = ImpossibleCheck(problem=self.problem)

        assert report_check(check) == 2
        assert capsys.readouterr() == ('', f'error: {self.problem}\n')
