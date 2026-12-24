"""Keeps the usage tables as parquet files: each write fills a new generation folder."""

import shutil
from contextlib import contextmanager
from copy import replace
from dataclasses import dataclass, fields
from itertools import chain, repeat
from typing import TYPE_CHECKING

import msgspec
import polars as pl
from filelock import FileLock, Timeout

from rygentic_usagetool.errors import StoreBusyError, StoreUnavailableError, StoreVersionError
from rygentic_usagetool.ingest.records import ResponseRecord
from rygentic_usagetool.store import (
    UsageTables,
    create_fact_table,
    create_tables,
    keep_first_responses,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable
    from pathlib import Path

    from rygentic_usagetool.ingest.records import FactBatch
    from rygentic_usagetool.store import UsageStore

TABLE_VERSION = 1
MANIFEST_NAME = 'manifest.json'
LOCK_NAME = 'write.lock'
GENERATION_PREFIX = 'generation-'
SOURCE_COLUMN = 'source_id'
TABLE_NAMES = tuple(table.name for table in fields(UsageTables))
FACT_NAMES = tuple(name for name in TABLE_NAMES if name != 'sources')


class Manifest(msgspec.Struct, frozen=True, kw_only=True):
    version: int
    generation: int


def tag_rows(table: pl.DataFrame, name: str, batches: tuple[FactBatch, ...]) -> pl.DataFrame:
    row_sources = chain.from_iterable(
        repeat(batch.source.source_id, len(getattr(batch, name))) for batch in batches
    )
    return table.with_columns(pl.Series(SOURCE_COLUMN, list(row_sources), dtype=pl.String))


def create_saved_tables(batches: tuple[FactBatch, ...]) -> UsageTables:
    every_response = create_fact_table(ResponseRecord, 'responses', batches)
    tables = replace(create_tables(batches), responses=every_response)
    tagged = {name: tag_rows(getattr(tables, name), name, batches) for name in FACT_NAMES}
    return replace(tables, **tagged)


def create_loaded_tables(saved: UsageTables) -> UsageTables:
    untagged = {name: getattr(saved, name).drop(SOURCE_COLUMN) for name in FACT_NAMES}
    tables = replace(saved, **untagged)
    return replace(tables, responses=keep_first_responses(tables.responses, tables.sessions))


def replace_source_rows(saved: UsageTables, added: UsageTables) -> UsageTables:
    is_kept = pl.col(SOURCE_COLUMN).is_in(added.sources[SOURCE_COLUMN].to_list()).not_()
    merged = {
        name: pl.concat([getattr(saved, name).filter(is_kept), getattr(added, name)])
        for name in TABLE_NAMES
    }
    return UsageTables(**merged)


def flag_deleted_transcripts(saved: UsageTables, source_ids: tuple[str, ...]) -> UsageTables:
    is_kept = pl.col(SOURCE_COLUMN).is_in(source_ids).not_()
    sessions = saved.sessions.with_columns(has_transcript=pl.col('has_transcript') & is_kept)
    return replace(saved, sessions=sessions)


@contextmanager
def translate_store_errors(root: Path) -> Generator[None]:
    try:
        yield
    except (OSError, msgspec.DecodeError, pl.exceptions.PolarsError) as error:
        raise StoreUnavailableError(path=root, reason=str(error)) from error


@dataclass(slots=True, kw_only=True, frozen=True)
class StoreGeneration:
    root: Path
    number: int

    @property
    def folder(self) -> Path:
        return self.root.joinpath(f'{GENERATION_PREFIX}{self.number}')

    def read_tables(self) -> UsageTables:
        if not self.number:
            return create_saved_tables(())

        tables = {
            name: pl.read_parquet(self.folder.joinpath(f'{name}.parquet'), glob=False)
            for name in TABLE_NAMES
        }
        return UsageTables(**tables)

    def remove_older(self) -> None:
        kept = {self.folder.name, replace(self, number=self.number - 1).folder.name}
        for folder in self.root.glob(f'{GENERATION_PREFIX}*'):
            if folder.name not in kept:
                shutil.rmtree(folder, ignore_errors=True)

    def publish(self, tables: UsageTables) -> None:
        self.folder.mkdir(exist_ok=True)
        for name in TABLE_NAMES:
            getattr(tables, name).write_parquet(self.folder.joinpath(f'{name}.parquet'))

        manifest = Manifest(version=TABLE_VERSION, generation=self.number)
        staged_path = self.root.joinpath(f'{MANIFEST_NAME}.tmp')
        staged_path.write_bytes(msgspec.json.encode(manifest))
        staged_path.replace(self.root.joinpath(MANIFEST_NAME))
        self.remove_older()


@dataclass(slots=True, kw_only=True, frozen=True)
class ParquetUsageStore:
    root: Path

    def find_current_generation(self) -> StoreGeneration:
        try:
            data = self.root.joinpath(MANIFEST_NAME).read_bytes()
        except FileNotFoundError:
            return StoreGeneration(root=self.root, number=0)

        manifest = msgspec.json.decode(data, type=Manifest)
        if manifest.version != TABLE_VERSION:
            raise StoreVersionError(path=self.root, found=manifest.version, expected=TABLE_VERSION)

        return StoreGeneration(root=self.root, number=manifest.generation)

    @contextmanager
    def lock_current_generation(self) -> Generator[StoreGeneration]:
        with translate_store_errors(self.root):
            self.root.mkdir(parents=True, exist_ok=True)
            try:
                with FileLock(self.root.joinpath(LOCK_NAME), timeout=0):
                    yield self.find_current_generation()
            except Timeout as error:
                raise StoreBusyError(path=self.root) from error

    def load(self) -> UsageTables:
        with translate_store_errors(self.root):
            saved = self.find_current_generation().read_tables()
            return create_loaded_tables(saved)

    def replace(self, batches: Iterable[FactBatch]) -> None:
        batches = tuple(batches)
        if not batches:
            return

        added = create_saved_tables(batches)
        with self.lock_current_generation() as current:
            successor = replace(current, number=current.number + 1)
            successor.publish(replace_source_rows(current.read_tables(), added))

    def mark_deleted(self, source_ids: Iterable[str]) -> None:
        source_ids = tuple(source_ids)
        if not source_ids:
            return

        with self.lock_current_generation() as current:
            saved = current.read_tables()
            flagged = flag_deleted_transcripts(saved, source_ids)
            if flagged.sessions.equals(saved.sessions):
                return

            successor = replace(current, number=current.number + 1)
            successor.publish(flagged)


def create_usage_store(root: Path) -> UsageStore:
    return ParquetUsageStore(root=root)
