"""Orders items by hash, so the same seed always gives the same order on every platform."""

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable


@dataclass(slots=True, kw_only=True, frozen=True)
class SeededOrder:
    seed: int
    label: str

    def rank(self, item: str) -> str:
        key = f'{self.seed}:{self.label}:{item}'
        return hashlib.sha256(key.encode()).hexdigest()

    def arrange(self, items: Iterable[str]) -> tuple[str, ...]:
        return tuple(sorted(items, key=self.rank))
