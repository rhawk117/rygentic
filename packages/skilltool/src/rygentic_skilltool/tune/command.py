"""The `tune` command line."""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.actions import create_tune_actions
from rygentic_skilltool.tune.collisions import DEFAULT_THRESHOLD
from rygentic_skilltool.tune.domain.values import Judge, LoopOptions
from rygentic_skilltool.tune.errors import TuneError
from rygentic_skilltool.tune.wiring import Settings, build_services

if TYPE_CHECKING:
    from rygentic_skilltool.tune.actions import TuneActionName

DEFAULT_STATE = Path('.skill-tuning/state.json')
DEFAULTS = LoopOptions()
REFUSED = 1
COULD_NOT_RUN = 2
ACTION_SUMMARIES: tuple[tuple[TuneActionName, str], ...] = (
    ('init', 'load skills and a trigger set'),
    ('next', 'print the next piece of work'),
    ('route', 'judge by real Claude Code routing'),
    ('submit', 'answer one packet'),
    ('status', 'print the stage and scores'),
    ('lint', 'find competing descriptions'),
    ('report', 'print the Markdown report'),
    ('apply', 'write the tuned descriptions'),
)


@dataclass(slots=True, kw_only=True, frozen=True)
class TuneHandler:
    action: TuneActionName

    def run(self, arguments: argparse.Namespace) -> str:
        settings = Settings(
            state=arguments.state,
            claude=arguments.claude,
            collision_threshold=arguments.threshold,
        )
        actions = create_tune_actions(build_services(settings))
        return actions[self.action].run(arguments)

    def handle(self, arguments: argparse.Namespace) -> int:
        try:
            output = self.run(arguments)
        except TuneError as problem:
            print(f'error: {problem}', file=sys.stderr)
            return REFUSED
        except OSError as problem:
            print(f'error: {problem}', file=sys.stderr)
            return COULD_NOT_RUN

        sys.stdout.write(output)
        return 0


type ActionParsers = dict[TuneActionName, argparse.ArgumentParser]


def create_action_parsers(parser: argparse.ArgumentParser) -> ActionParsers:
    commands = parser.add_subparsers(metavar='COMMAND', required=True)
    parsers: ActionParsers = {}
    for name, summary in ACTION_SUMMARIES:
        parsers[name] = commands.add_parser(name, help=summary, description=summary)
        parsers[name].set_defaults(handler=TuneHandler(action=name))

    return parsers


def configure_init(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--skills', type=Path, nargs='+', required=True, metavar='PATH')
    parser.add_argument('--triggers', type=Path, required=True, metavar='FILE')
    parser.add_argument('--force', action='store_true', help='replace an existing run')
    parser.add_argument('--judge', type=Judge, choices=list(Judge), default=DEFAULTS.judge)
    parser.add_argument('--model', default=DEFAULTS.routing.model, help='routing model')
    parser.add_argument('--concurrency', type=int, default=DEFAULTS.routing.concurrency)
    parser.add_argument('--timeout', type=float, default=DEFAULTS.routing.timeout_seconds)
    parser.add_argument('--validation-fraction', type=float, default=DEFAULTS.validation_fraction)
    parser.add_argument('--batch-size', type=int, default=DEFAULTS.batch_size)
    parser.add_argument('--max-rounds', type=int, default=DEFAULTS.max_rounds)
    parser.add_argument('--patience', type=int, default=DEFAULTS.patience)
    parser.add_argument('--seed', type=int, default=DEFAULTS.seed)


def configure_submit(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--packet', required=True)
    parser.add_argument(
        '--answer',
        type=Path,
        required=True,
        metavar='FILE',
        help='answer JSON file',
    )


def configure_route(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--claude', help='path to the claude executable')


def configure_lint(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--skills', type=Path, nargs='+', required=True, metavar='PATH')
    parser.add_argument('--threshold', type=float, default=DEFAULT_THRESHOLD)


def configure_apply(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--dry-run', action='store_true')


def configure_tune(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--state', type=Path, default=DEFAULT_STATE, metavar='FILE')
    parser.set_defaults(claude=None, threshold=DEFAULT_THRESHOLD)
    parsers = create_action_parsers(parser)
    configure_init(parsers['init'])
    configure_route(parsers['route'])
    configure_submit(parsers['submit'])
    configure_lint(parsers['lint'])
    configure_apply(parsers['apply'])
