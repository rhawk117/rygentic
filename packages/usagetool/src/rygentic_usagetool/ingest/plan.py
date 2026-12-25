"""Decides which found sources to read, by comparing them with the saved records."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from rygentic_usagetool.ingest.records import SourceRecord
    from rygentic_usagetool.ingest.sources import SourceItem

PARSER_VERSION = 1


@dataclass(slots=True, kw_only=True, frozen=True)
class IngestPlan:
    added: tuple[SourceItem, ...]
    changed: tuple[SourceItem, ...]
    unchanged: tuple[SourceItem, ...]
    left_out: tuple[SourceRecord, ...]


def is_current(
    item: SourceItem, saved_versions: dict[str, tuple[str, int]], parser_version: int
) -> bool:
    return saved_versions[item.source_id] == (item.fingerprint, parser_version)


def plan_ingest(
    found: Iterable[SourceItem], saved: Iterable[SourceRecord], *, parser_version: int
) -> IngestPlan:
    found = tuple(found)
    records = {record.source_id: record for record in saved}
    versions = {
        source_id: (record.fingerprint, record.parser_version)
        for source_id, record in records.items()
    }
    known = tuple(item for item in found if item.source_id in versions)
    found_ids = {item.source_id for item in found}
    return IngestPlan(
        added=tuple(item for item in found if item.source_id not in versions),
        changed=tuple(item for item in known if not is_current(item, versions, parser_version)),
        unchanged=tuple(item for item in known if is_current(item, versions, parser_version)),
        left_out=tuple(
            record for source_id, record in records.items() if source_id not in found_ids
        ),
    )
