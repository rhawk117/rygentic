"""The options of the command line, and the scope they name."""

import argparse
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from itertools import chain, starmap
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_usagetool.aggregate.aggregate import DimensionFilter
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.scope import EverythingScope, Period, RepositoryScope, SessionScope

if TYPE_CHECKING:
    from collections.abc import Iterable

    from rygentic_usagetool.aggregate.metrics import Dimension
    from rygentic_usagetool.locate import RepositoryLocator
    from rygentic_usagetool.scope import Scope

DEFAULT_SPAN = timedelta(days=14)
DAY_COUNT = re.compile(r'([0-9]{1,5})d')
EARLIEST_YEAR = 1970
LATEST_YEAR = 2999

type Bound = date | timedelta


def parse_count(value: str) -> int:
    if not value.isdecimal():
        message = f'expected a whole number from 0, got {value!r}'
        raise argparse.ArgumentTypeError(message)

    return int(value)


def parse_date(value: str) -> date:
    message = f'expected a date such as 2026-03-01 or days such as 14d, got {value!r}'
    try:
        day = date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(message) from error

    if not EARLIEST_YEAR <= day.year <= LATEST_YEAR:
        raise argparse.ArgumentTypeError(message)

    return day


def parse_bound(value: str) -> Bound:
    if found := DAY_COUNT.fullmatch(value):
        return timedelta(days=int(found[1]))

    return parse_date(value)


def parse_names(value: str) -> tuple[str, ...]:
    names = tuple(filter(None, map(str.strip, value.split(','))))
    if not names:
        message = f'expected names separated by commas, got {value!r}'
        raise argparse.ArgumentTypeError(message)

    return names


def list_dimensions() -> list[Dimension]:
    metrics = create_metric_catalog().metrics
    return sorted(set(chain.from_iterable(metric.dimensions for metric in metrics)))


def parse_dimension(value: str) -> Dimension:
    dimensions = list_dimensions()
    found = next((dimension for dimension in dimensions if dimension == value), None)
    if found is None:
        message = f'unknown dimension {value!r}: the dimensions are {", ".join(dimensions)}'
        raise argparse.ArgumentTypeError(message)

    return found


def parse_dimensions(value: str) -> tuple[Dimension, ...]:
    return tuple(dict.fromkeys(map(parse_dimension, parse_names(value))))


def parse_condition(value: str) -> tuple[Dimension, str]:
    name, separator, wanted = value.partition('=')
    if not separator:
        message = f'expected DIMENSION=VALUE, got {value!r}'
        raise argparse.ArgumentTypeError(message)

    return parse_dimension(name), wanted


def create_filter(dimension: Dimension, values: list[str]) -> DimensionFilter:
    return DimensionFilter(dimension=dimension, values=tuple(values))


def build_filters(conditions: Iterable[tuple[Dimension, str]]) -> tuple[DimensionFilter, ...]:
    values_by_dimension: defaultdict[Dimension, list[str]] = defaultdict(list)
    for dimension, value in conditions:
        values_by_dimension[dimension].append(value)

    return tuple(starmap(create_filter, values_by_dimension.items()))


def add_store_option(parser: argparse.ArgumentParser, *, required: bool = True) -> None:
    parser.add_argument(
        '--store', type=Path, required=required, metavar='DIR', help='the folder of the store'
    )


def add_scope_options(parser: argparse.ArgumentParser, *, required: bool = True) -> None:
    targets = parser.add_mutually_exclusive_group(required=required)
    targets.add_argument('--session', metavar='ID', help='one session')
    targets.add_argument(
        '--repo', metavar='PATH', help='a repository, or any folder or worktree of it'
    )
    targets.add_argument('--all', action='store_true', help='every repository')
    parser.add_argument(
        '--include-temporary',
        action='store_true',
        help='with --all, also sessions under the temporary folder',
    )
    parser.add_argument(
        '--since',
        type=parse_bound,
        metavar='WHEN',
        help='a date or days such as 14d, in UTC (default 14 days before --until)',
    )
    parser.add_argument(
        '--until',
        type=parse_bound,
        metavar='WHEN',
        help='a date, which is included, or days such as 7d ago, in UTC (default now)',
    )


def read_now() -> datetime:
    return datetime.now(UTC)


def start_day(day: date) -> datetime:
    return datetime.combine(day, time(), UTC)


@dataclass(slots=True, kw_only=True, frozen=True)
class ScopeReader:
    locator: RepositoryLocator
    now: datetime = field(default_factory=read_now)

    def read_end(self, until: Bound | None) -> datetime:
        if until is None:
            return self.now

        if isinstance(until, timedelta):
            return self.now - until

        return start_day(until) + timedelta(days=1)

    def read_start(self, since: Bound | None, end: datetime) -> datetime:
        if since is None:
            return end - DEFAULT_SPAN

        if isinstance(since, timedelta):
            return self.now - since

        return start_day(since)

    def read_period(self, arguments: argparse.Namespace) -> Period:
        end = self.read_end(arguments.until)
        return Period(start=self.read_start(arguments.since, end), end=end)

    def get_scope_problem(self, arguments: argparse.Namespace) -> str | None:
        if arguments.session is None and arguments.repo is None and not arguments.all:
            return 'one of the arguments --session --repo --all is required'

        if arguments.include_temporary and not arguments.all:
            return '--include-temporary needs --all'

        has_bounds = arguments.since is not None or arguments.until is not None
        if arguments.session is not None and has_bounds:
            return '--since and --until do not apply to --session'

        period = self.read_period(arguments)
        if period.start >= period.end:
            return '--since must be before --until'

        return None

    def read_scope(self, arguments: argparse.Namespace) -> Scope:
        if arguments.session is not None:
            return SessionScope(session_id=arguments.session)

        period = self.read_period(arguments)
        if arguments.repo is None:
            return EverythingScope(period=period, include_temporary=arguments.include_temporary)

        folder = str(Path(arguments.repo).resolve())
        return RepositoryScope(root=Path(self.locator.locate(folder)), period=period)
