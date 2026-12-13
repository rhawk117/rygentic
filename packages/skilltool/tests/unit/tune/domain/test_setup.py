from typing import TYPE_CHECKING

from hypothesis import given
from hypothesis import strategies as st

from packages.skilltool.tests.unit.tune.domain.runs import build_setup
from packages.skilltool.tests.unit.tune.strategies import run_setups

if TYPE_CHECKING:
    from rygentic_skilltool.tune.domain.setup import RunSetup


class TestPlanRecords:
    counts = st.integers(min_value=1, max_value=40)
    batch_sizes = st.integers(min_value=1, max_value=12)

    @given(count=counts, batch_size=batch_sizes)
    def test_records_partition_the_requests(self, count: int, batch_size: int) -> None:
        setup = build_setup(count, batch_size)
        ids = [example.request_id for example in setup.examples]

        records = setup.plan_records(1, ids)

        planned = [request_id for record in records for request_id in record.request_ids]
        assert sorted(planned) == sorted(ids)
        assert all(len(record.request_ids) <= batch_size for record in records)

    @given(setup=run_setups(), first=st.integers(min_value=1, max_value=50))
    def test_the_same_seed_gives_the_same_plan(self, setup: RunSetup, first: int) -> None:
        ids = [example.request_id for example in setup.examples]

        assert setup.plan_records(first, ids) == setup.plan_records(first, ids)
