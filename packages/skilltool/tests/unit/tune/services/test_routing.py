from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.tune.domain.values import Judge, Stage
from rygentic_skilltool.tune.errors import (
    JudgeNotRoutedError,
    NothingToRouteError,
    RoutingFailedError,
)

from packages.skilltool.tests.fakes import BUILTIN_COMPETITORS
from packages.skilltool.tests.samples import TRIGGERS
from packages.skilltool.tests.unit.tune.services.runs import (
    create_sample_run,
    sample_options,
    start_request,
)

if TYPE_CHECKING:
    from packages.skilltool.tests.unit.tune.services.runs import MemoryRun


@pytest.fixture
def routed_run() -> MemoryRun:
    run = create_sample_run()
    run.tuning.start(start_request(sample_options(Judge.CLAUDE_CODE)))
    return run


@pytest.fixture
def one_packet_run() -> MemoryRun:
    run = create_sample_run()
    options = sample_options(Judge.CLAUDE_CODE, batch_size=len(TRIGGERS))
    run.tuning.start(start_request(options))
    return run


class TestRoutePending:
    async def test_every_request_is_judged(self, routed_run: MemoryRun) -> None:
        status = await routed_run.routing.route_pending()

        baseline = routed_run.state.history.baseline
        assert status.stage == Stage.PROPOSING.value
        assert baseline is not None
        assert len(baseline.verdicts) == len(TRIGGERS)

    @pytest.mark.regression
    async def test_a_failed_session_keeps_the_finished_ones_of_its_packet(
        self, one_packet_run: MemoryRun
    ) -> None:
        one_packet_run.routers.fail_on = 'tokyo'

        with pytest.raises(RoutingFailedError, match='tokyo'):
            await one_packet_run.routing.route_pending()

        assert len(one_packet_run.state.in_progress.verdicts) == len(TRIGGERS) - 1

    async def test_a_rerun_after_a_failure_finishes_the_judging(
        self, routed_run: MemoryRun
    ) -> None:
        routed_run.routers.fail_on = 'haiku'
        with pytest.raises(RoutingFailedError):
            await routed_run.routing.route_pending()

        routed_run.routers.fail_on = None
        await routed_run.routing.route_pending()

        assert routed_run.state.stage is Stage.PROPOSING

    async def test_routing_outside_judging_is_refused(self, routed_run: MemoryRun) -> None:
        await routed_run.routing.route_pending()

        with pytest.raises(NothingToRouteError):
            await routed_run.routing.route_pending()

        assert routed_run.routers.built == 1

    async def test_a_judge_without_a_router_is_refused(self, started_run: MemoryRun) -> None:
        with pytest.raises(JudgeNotRoutedError):
            await started_run.routing.route_pending()

        assert started_run.routers.built == 0

    async def test_other_skills_claude_listed_are_recorded(self, routed_run: MemoryRun) -> None:
        await routed_run.routing.route_pending()

        assert set(routed_run.state.competitors) == BUILTIN_COMPETITORS
        assert 'code-review, debug' in routed_run.publishing.report()
