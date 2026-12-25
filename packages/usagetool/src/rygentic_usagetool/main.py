"""Collects Claude Code session metadata into a local store and analyzes it, as JSON."""

import argparse
import logging
import logging.config
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.cli import COULD_NOT_CHECK, Arguments
from rygentic_core.errors import CannotCheckError

from rygentic_usagetool.arguments import ScopeReader
from rygentic_usagetool.command import (
    CommandContext,
    configure_aggregate,
    configure_collect,
    configure_excerpt,
    configure_query,
    configure_report,
    configure_scopes,
)
from rygentic_usagetool.ingest.sources import SubagentSource, TranscriptSource
from rygentic_usagetool.locate import GitRepositoryLocator
from rygentic_usagetool.parquet_store import create_usage_store

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from rygentic_usagetool.ingest.sources import UsageSource
    from rygentic_usagetool.locate import RepositoryLocator
    from rygentic_usagetool.store import UsageStore

CLOSED_PIPE = 1

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True, frozen=True)
class LocalAdapters:
    locator: RepositoryLocator = field(default_factory=GitRepositoryLocator)

    def create_transcript_source(self, config_dir: Path) -> TranscriptSource:
        return TranscriptSource(config_dir=config_dir, locator=self.locator)

    def create_sources(self, config_dir: Path) -> tuple[UsageSource, ...]:
        return (
            self.create_transcript_source(config_dir),
            SubagentSource(config_dir=config_dir, locator=self.locator),
        )

    def create_store(self, root: Path) -> UsageStore:
        return create_usage_store(root)


def find_config_dir(environment: Mapping[str, str]) -> Path:
    configured = environment.get('CLAUDE_CONFIG_DIR', '')
    if configured:
        return Path(configured)

    return Path.home().joinpath('.claude')


def create_parser(environment: Mapping[str, str]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='rygentic-usagetool',
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(metavar='COMMAND', required=True)
    locator = GitRepositoryLocator()
    context = CommandContext(
        adapters=LocalAdapters(locator=locator),
        scope_reader=ScopeReader(locator=locator),
        config_dir=find_config_dir(environment),
    )
    descriptions = {
        configure_scopes: ('scopes', 'list the repositories that have sessions'),
        configure_collect: ('collect', 'save what changed since the last run into the store'),
        configure_aggregate: ('aggregate', 'compute metrics over dimensions and time'),
        configure_report: ('report', 'report totals, trends and insights'),
        configure_query: ('query', 'run one SQL statement over the saved tables'),
        configure_excerpt: ('excerpt', 'read the messages around one entry, secrets masked'),
    }
    for configure, (name, description) in descriptions.items():
        configure(commands.add_parser(name, help=description, description=description), context)

    return parser


def run_command(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> int:
    try:
        arguments = parser.parse_args(argv, namespace=Arguments())
        return arguments.handler.handle(arguments)
    finally:
        sys.stdout.flush()


def discard_stdout() -> None:
    discarded = os.open(os.devnull, os.O_WRONLY)
    os.dup2(discarded, sys.stdout.fileno())


def configure_logging() -> None:
    logging.config.dictConfig({
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {'plain': {'format': '%(message)s'}},
        'handlers': {
            'stderr': {
                'class': 'logging.StreamHandler',
                'formatter': 'plain',
                'stream': 'ext://sys.stderr',
            }
        },
        'loggers': {'rygentic_usagetool': {'handlers': ['stderr'], 'propagate': False}},
    })


def report_problem(problem: CannotCheckError) -> int:
    logger.error('error: %s', ' '.join(str(problem).split()))
    return COULD_NOT_CHECK


def main(argv: Sequence[str] | None = None, environment: Mapping[str, str] | None = None) -> int:
    configure_logging()
    environment = os.environ if environment is None else environment
    parser = create_parser(environment)
    try:
        return run_command(parser, argv)
    except CannotCheckError as problem:
        return report_problem(problem)
    except BrokenPipeError:
        discard_stdout()
        return CLOSED_PIPE


if __name__ == '__main__':
    raise SystemExit(main())
