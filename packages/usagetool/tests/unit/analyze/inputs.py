"""Builders for the input of an analysis, from the facts of each session."""

from copy import replace
from typing import TYPE_CHECKING, Any

import msgspec
from rygentic_usagetool.aggregate.aggregate import Aggregator
from rygentic_usagetool.aggregate.catalog import create_metric_catalog
from rygentic_usagetool.analyze.model import AnalysisInput, AnalysisOptions
from rygentic_usagetool.ingest.records import FactBatch
from rygentic_usagetool.store import create_tables

from packages.usagetool.tests.records import build_call, build_session, build_source

if TYPE_CHECKING:
    from rygentic_usagetool.ingest.records import CallRecord
    from rygentic_usagetool.store import UsageTables


def create_call(session_id: str, index: int, **changes: object) -> CallRecord:
    call = msgspec.structs.replace(
        build_call(session_id),
        call_id=f'{session_id}-{index}',
        entry_uuid=f'{session_id}-{index}',
    )
    return msgspec.structs.replace(call, **changes)


def create_session_batch(session_id: str, **facts: Any) -> FactBatch:
    batch = FactBatch(source=build_source(session_id), sessions=(build_session(session_id),))
    return replace(batch, **facts)


def create_input(tables: UsageTables, options: AnalysisOptions | None = None) -> AnalysisInput:
    return AnalysisInput(
        current=tables,
        previous=None,
        aggregator=Aggregator(catalog=create_metric_catalog()),
        options=options or AnalysisOptions(resamples=200),
    )


def create_empty_input() -> AnalysisInput:
    return create_input(create_tables(()))
