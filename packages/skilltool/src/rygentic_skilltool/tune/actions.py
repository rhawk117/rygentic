"""What each `tune` command runs and prints."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from rygentic_skilltool.tune.domain.values import LoopOptions, RoutingOptions
from rygentic_skilltool.tune.services import StartRequest
from rygentic_skilltool.tune.store import encode_json

if TYPE_CHECKING:
    import argparse

    from rygentic_skilltool.tune.services import (
        PublishingService,
        RoutingService,
        TuningService,
    )
    from rygentic_skilltool.tune.wiring import TuneServices

type TuneActionName = Literal[
    'init', 'next', 'route', 'submit', 'status', 'lint', 'report', 'apply'
]


@runtime_checkable
class TuneAction(Protocol):
    def run(self, arguments: argparse.Namespace, /) -> str: ...


type TuneActions = dict[TuneActionName, TuneAction]


def loop_options(arguments: argparse.Namespace) -> LoopOptions:
    routing = RoutingOptions(
        concurrency=arguments.concurrency,
        timeout_seconds=arguments.timeout,
        model=arguments.model,
    )
    return LoopOptions(
        judge=arguments.judge,
        routing=routing,
        validation_fraction=arguments.validation_fraction,
        batch_size=arguments.batch_size,
        max_rounds=arguments.max_rounds,
        patience=arguments.patience,
        seed=arguments.seed,
    )


@dataclass(slots=True, kw_only=True, frozen=True)
class InitAction:
    tuning: TuningService

    def run(self, arguments: argparse.Namespace) -> str:
        request = StartRequest(
            skills=tuple(arguments.skills),
            triggers=arguments.triggers,
            options=loop_options(arguments),
            force=arguments.force,
        )
        return encode_json(self.tuning.start(request))


@dataclass(slots=True, kw_only=True, frozen=True)
class NextAction:
    tuning: TuningService

    def run(self, _arguments: argparse.Namespace) -> str:
        return encode_json(self.tuning.next_work())


@dataclass(slots=True, kw_only=True, frozen=True)
class RouteAction:
    routing: RoutingService

    def run(self, _arguments: argparse.Namespace) -> str:
        return encode_json(asyncio.run(self.routing.route_pending()))


@dataclass(slots=True, kw_only=True, frozen=True)
class SubmitAction:
    tuning: TuningService

    def run(self, arguments: argparse.Namespace) -> str:
        answer = arguments.answer.read_bytes()
        return encode_json(self.tuning.submit(arguments.packet, answer))


@dataclass(slots=True, kw_only=True, frozen=True)
class StatusAction:
    tuning: TuningService

    def run(self, _arguments: argparse.Namespace) -> str:
        return encode_json(self.tuning.status())


@dataclass(slots=True, kw_only=True, frozen=True)
class LintAction:
    publishing: PublishingService

    def run(self, arguments: argparse.Namespace) -> str:
        return encode_json(self.publishing.lint(arguments.skills))


@dataclass(slots=True, kw_only=True, frozen=True)
class ReportAction:
    publishing: PublishingService

    def run(self, _arguments: argparse.Namespace) -> str:
        return self.publishing.report()


@dataclass(slots=True, kw_only=True, frozen=True)
class ApplyAction:
    publishing: PublishingService

    def run(self, arguments: argparse.Namespace) -> str:
        return encode_json(self.publishing.apply(dry_run=arguments.dry_run))


def create_tune_actions(services: TuneServices) -> TuneActions:
    return {
        'init': InitAction(tuning=services.tuning),
        'next': NextAction(tuning=services.tuning),
        'route': RouteAction(routing=services.routing),
        'submit': SubmitAction(tuning=services.tuning),
        'status': StatusAction(tuning=services.tuning),
        'lint': LintAction(publishing=services.publishing),
        'report': ReportAction(publishing=services.publishing),
        'apply': ApplyAction(publishing=services.publishing),
    }
