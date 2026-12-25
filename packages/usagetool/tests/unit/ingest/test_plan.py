from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING

import msgspec
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.ingest.plan import plan_ingest
from rygentic_usagetool.ingest.sources import SourceItem

from packages.usagetool.tests.records import build_source

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import SourceRecord

SOURCE_IDS = st.sampled_from(('a', 'b', 'c', 'd'))
FINGERPRINTS = st.sampled_from(('1:1', '2:2'))
VERSIONS = st.integers(min_value=1, max_value=2)

found_items = st.lists(
    st.builds(
        SourceItem,
        source_id=SOURCE_IDS,
        kind=st.just('transcript'),
        session_id=st.none(),
        path=st.just(Path('transcript.jsonl')),
        fingerprint=FINGERPRINTS,
    ),
    unique_by=attrgetter('source_id'),
)
saved_records = st.lists(
    st.builds(
        msgspec.structs.replace,
        st.just(build_source()),
        source_id=SOURCE_IDS,
        fingerprint=FINGERPRINTS,
        parser_version=VERSIONS,
    ),
    unique_by=attrgetter('source_id'),
)


@given(found=found_items, saved=saved_records, parser_version=VERSIONS)
def test_every_source_lands_in_the_group_its_saved_record_calls_for(
    found: list[SourceItem], saved: list[SourceRecord], parser_version: int
) -> None:
    plan = plan_ingest(found, saved, parser_version=parser_version)

    records = {record.source_id: record for record in saved}
    assert sorted(plan.added + plan.changed + plan.unchanged, key=found.index) == found
    assert all(item.source_id not in records for item in plan.added)
    assert all(
        (records[item.source_id].fingerprint, records[item.source_id].parser_version)
        == (item.fingerprint, parser_version)
        for item in plan.unchanged
    )
    assert all(
        (records[item.source_id].fingerprint, records[item.source_id].parser_version)
        != (item.fingerprint, parser_version)
        for item in plan.changed
    )
    left_out_ids = records.keys() - {item.source_id for item in found}
    assert plan.left_out == tuple(
        record for source_id, record in records.items() if source_id in left_out_ids
    )
