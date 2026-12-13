from typing import TYPE_CHECKING

import pytest

from packages.skilltool.tests.unit.tune.services.runs import (
    RunDriver,
    create_sample_run,
    sample_options,
    start_request,
)

if TYPE_CHECKING:
    from packages.skilltool.tests.agent import ScriptedAgent
    from packages.skilltool.tests.unit.tune.services.runs import MemoryRun


@pytest.fixture
def started_run() -> MemoryRun:
    run = create_sample_run()
    run.tuning.start(start_request(sample_options()))
    return run


@pytest.fixture
def run_driver(started_run: MemoryRun, scripted_agent: ScriptedAgent) -> RunDriver:
    return RunDriver(run=started_run, agent=scripted_agent)


@pytest.fixture
def finished_run(run_driver: RunDriver) -> MemoryRun:
    run_driver.drive()
    return run_driver.run
