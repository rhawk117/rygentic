"""Builds the tuning services over the real file system and the real claude."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rygentic_skilltool.tune.collisions import DEFAULT_THRESHOLD, Bm25CollisionDetector
from rygentic_skilltool.tune.domain.state import LoopState
from rygentic_skilltool.tune.domain.values import Judge
from rygentic_skilltool.tune.routing.router import ClaudeCodeRouterFactory
from rygentic_skilltool.tune.services import PublishingService, RoutingService, TuningService
from rygentic_skilltool.tune.store import FilePacketPublisher, JsonLoopStore, StateCodec

if TYPE_CHECKING:
    from pathlib import Path

PACKET_FOLDER = 'packets'
STATE_CODEC = StateCodec(state_type=LoopState)


@dataclass(slots=True, kw_only=True, frozen=True)
class Settings:
    state: Path
    claude: str | None = None
    collision_threshold: float = DEFAULT_THRESHOLD


@dataclass(slots=True, kw_only=True, frozen=True)
class TuneServices:
    tuning: TuningService
    routing: RoutingService
    publishing: PublishingService


def build_services(settings: Settings) -> TuneServices:
    store = JsonLoopStore(path=settings.state, codec=STATE_CODEC)
    collisions = Bm25CollisionDetector(threshold=settings.collision_threshold)
    packets = FilePacketPublisher(directory=settings.state.parent.joinpath(PACKET_FOLDER))
    routers = {Judge.CLAUDE_CODE: ClaudeCodeRouterFactory(executable=settings.claude)}

    tuner = TuningService(
        store=store,
        packets=packets,
        collisions=collisions,
    )
    router = RoutingService(store=store, routers=routers)
    publisher = PublishingService(store=store, collisions=collisions)

    return TuneServices(tuning=tuner, routing=router, publishing=publisher)
