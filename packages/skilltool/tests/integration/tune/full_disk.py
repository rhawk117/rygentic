"""A temporary file whose disk is full after a few bytes."""

import errno
from dataclasses import dataclass
from typing import TYPE_CHECKING, Self, TypedDict, Unpack

if TYPE_CHECKING:
    from pathlib import Path


class StagingOptions(TypedDict):
    dir: Path
    prefix: str
    suffix: str
    delete: bool
    delete_on_close: bool


@dataclass(slots=True, kw_only=True, frozen=True)
class TornFile:
    path: Path
    kept_bytes: int
    delete: bool

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self.delete:
            self.path.unlink(missing_ok=True)

    def write(self, data: bytes) -> int:
        self.path.write_bytes(data[: self.kept_bytes])
        raise OSError(errno.ENOSPC, 'simulated full disk', str(self.path))


@dataclass(slots=True, kw_only=True, frozen=True)
class FullDisk:
    kept_bytes: int

    def open_staging(self, **options: Unpack[StagingOptions]) -> TornFile:
        name = f'{options["prefix"]}torn{options["suffix"]}'
        return TornFile(
            path=options['dir'].joinpath(name),
            kept_bytes=self.kept_bytes,
            delete=options['delete'],
        )
