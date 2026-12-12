"""A stand-in for Claude Code that records what it was asked to validate."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import anyio

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_core.errors import CannotCheckError
    from rygentic_core.findings import Finding


@dataclass(slots=True, kw_only=True, frozen=True)
class StagedTarget:
    name: str
    files: tuple[str, ...]


@dataclass(slots=True, kw_only=True, frozen=True)
class FakeValidator:
    findings: tuple[Finding, ...] = ()
    problem: CannotCheckError | None = None
    targets: list[StagedTarget] = field(default_factory=list)

    async def validate(self, target: Path, *, include_manifest: bool = True) -> list[Finding]:
        assert not include_manifest
        root = anyio.Path(target)
        files = [
            str(path.relative_to(root)) async for path in root.rglob('*.*') if await path.is_file()
        ]
        self.targets.append(StagedTarget(name=target.name, files=tuple(sorted(files))))
        if self.problem:
            raise self.problem

        return list(self.findings)
