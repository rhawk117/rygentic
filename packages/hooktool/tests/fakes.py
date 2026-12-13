"""A stand-in for Claude Code that records what it was asked to validate."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import anyio

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_core.errors import CannotCheckError
    from rygentic_core.findings import Finding


@dataclass(slots=True, kw_only=True, frozen=True)
class FakeValidator:
    findings: tuple[Finding, ...] = ()
    problem: CannotCheckError | None = None
    staged: list[dict[str, str]] = field(default_factory=list)

    async def validate(self, target: Path, *, include_manifest: bool = True) -> list[Finding]:
        assert not include_manifest
        root = anyio.Path(target)
        self.staged.append({
            path.relative_to(root).as_posix(): await path.read_text(encoding='utf-8')
            async for path in root.rglob('*.json')
        })
        if self.problem:
            raise self.problem

        return list(self.findings)
