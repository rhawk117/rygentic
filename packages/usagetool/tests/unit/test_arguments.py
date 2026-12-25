import argparse
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.arguments import (
    ScopeReader,
    add_scope_options,
    build_filters,
    parse_bound,
    parse_condition,
    parse_count,
    parse_dimensions,
)
from rygentic_usagetool.scope import EverythingScope, Period, RepositoryScope, SessionScope

if TYPE_CHECKING:
    from collections.abc import Callable

    from _pytest.mark import ParameterSet

NOW = datetime(2026, 3, 20, 12, tzinfo=UTC)


@dataclass(slots=True, kw_only=True, frozen=True)
class RejectedValue:
    name: str
    parse: Callable[[str], object]
    value: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def rejected_value_cases() -> pytest.MarkDecorator:
    cases = (
        RejectedValue(name='word', parse=parse_bound, value='yesterday'),
        RejectedValue(name='year-too-early', parse=parse_bound, value='1969-12-31'),
        RejectedValue(name='too-many-days', parse=parse_bound, value='999999d'),
        RejectedValue(name='negative-count', parse=parse_count, value='-1'),
        RejectedValue(name='unknown-dimension', parse=parse_dimensions, value='tool,colour'),
        RejectedValue(name='no-name', parse=parse_dimensions, value=','),
        RejectedValue(name='condition-without-value', parse=parse_condition, value='tool'),
    )
    return pytest.mark.parametrize('rejected', [case.param for case in cases])


@dataclass(slots=True, kw_only=True, frozen=True)
class WrongScope:
    name: str
    argv: tuple[str, ...]
    problem: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def scope_problem_cases() -> pytest.MarkDecorator:
    cases = (
        WrongScope(name='no-target', argv=(), problem='is required'),
        WrongScope(
            name='temporary-session',
            argv=('--session', 's1', '--include-temporary'),
            problem='needs --all',
        ),
        WrongScope(
            name='bounded-session',
            argv=('--session', 's1', '--since', '2d'),
            problem='do not apply',
        ),
        WrongScope(
            name='reversed',
            argv=('--all', '--since', '1d', '--until', '2d'),
            problem='must be before',
        ),
    )
    return pytest.mark.parametrize('wrong', [case.param for case in cases])


@dataclass(slots=True, kw_only=True, frozen=True)
class RecordingLocator:
    repository: str = '/work/app'
    located: list[str] = field(default_factory=list)

    def locate(self, cwd: str) -> str:
        self.located.append(cwd)
        return self.repository


def parse_scope_options(*argv: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    add_scope_options(parser, required=False)
    return parser.parse_args(argv)


@pytest.fixture
def scope_reader() -> ScopeReader:
    return ScopeReader(locator=RecordingLocator(), now=NOW)


class TestValues:
    days = st.dates(min_value=date(1970, 1, 1), max_value=date(2999, 12, 31))
    day_counts = st.integers(min_value=0, max_value=99_999)

    @given(day=days)
    def test_a_date_is_read_back(self, day: date) -> None:
        assert parse_bound(day.isoformat()) == day

    @given(count=day_counts)
    def test_a_number_of_days_is_read_as_a_span(self, count: int) -> None:
        assert parse_bound(f'{count}d') == timedelta(days=count)

    def test_conditions_on_one_dimension_are_joined(self) -> None:
        conditions = map(parse_condition, ('tool=Bash', 'program=git', 'tool=Read'))

        filters = build_filters(conditions)

        assert [(found.dimension, found.values) for found in filters] == [
            ('tool', ('Bash', 'Read')),
            ('program', ('git',)),
        ]

    @rejected_value_cases()
    def test_a_wrong_value_is_rejected(self, rejected: RejectedValue) -> None:
        with pytest.raises(argparse.ArgumentTypeError):
            rejected.parse(rejected.value)


class TestScopeReader:
    def test_the_default_is_the_last_fourteen_days(self, scope_reader: ScopeReader) -> None:
        scope = scope_reader.read_scope(parse_scope_options('--all'))

        assert scope == EverythingScope(period=Period(start=NOW - timedelta(days=14), end=NOW))

    def test_a_date_given_as_the_end_is_included(self, scope_reader: ScopeReader) -> None:
        arguments = parse_scope_options('--all', '--since', '2026-03-01', '--until', '2026-03-02')

        period = scope_reader.read_period(arguments)

        assert period == Period(
            start=datetime(2026, 3, 1, tzinfo=UTC), end=datetime(2026, 3, 3, tzinfo=UTC)
        )

    def test_a_folder_means_its_repository(self, scope_reader: ScopeReader) -> None:
        scope = scope_reader.read_scope(parse_scope_options('--repo', '/work/app/sub'))

        assert isinstance(scope, RepositoryScope)
        assert scope.root == Path('/work/app')
        assert scope_reader.locator == RecordingLocator(located=[str(Path('/work/app/sub'))])

    def test_a_session_has_no_period(self, scope_reader: ScopeReader) -> None:
        scope = scope_reader.read_scope(parse_scope_options('--session', 's1'))

        assert scope == SessionScope(session_id='s1')

    @scope_problem_cases()
    def test_a_wrong_scope_is_named(self, scope_reader: ScopeReader, wrong: WrongScope) -> None:
        found = scope_reader.get_scope_problem(parse_scope_options(*wrong.argv))

        assert found is not None
        assert wrong.problem in found
