"""Sample values of every kind a run stores, with strategies that build them."""

from enum import StrEnum, auto

import msgspec
from hypothesis import strategies as st


class Shade(StrEnum):
    LIGHT = auto()
    DARK = auto()


class Leaf(msgspec.Struct, frozen=True, kw_only=True):
    label: str
    weight: float


class SampleState(msgspec.Struct, frozen=True, kw_only=True):
    name: str
    count: int
    enabled: bool
    shade: Shade
    blob: bytes
    tags: tuple[str, ...]
    scores: dict[str, int]
    leaves: tuple[Leaf, ...]
    parent: Leaf | None = None


class SamplePacket(msgspec.Struct, frozen=True, kw_only=True):
    packet_id: str
    state: SampleState


class SampleAnswer(msgspec.Struct, frozen=True, kw_only=True):
    approved: bool
    reason: str


INT64 = st.integers(min_value=-(2**63), max_value=2**63 - 1)
LEAVES = st.builds(Leaf, label=st.text(), weight=st.floats(allow_nan=False, allow_infinity=False))
SAMPLE_STATES = st.builds(
    SampleState,
    name=st.text(),
    count=INT64,
    enabled=st.booleans(),
    shade=st.sampled_from(Shade),
    blob=st.binary(),
    tags=st.lists(st.text(), max_size=4).map(tuple),
    scores=st.dictionaries(st.text(), INT64, max_size=4),
    leaves=st.lists(LEAVES, max_size=4).map(tuple),
    parent=st.none() | LEAVES,
)
SAMPLE_ANSWERS = st.builds(SampleAnswer, approved=st.booleans(), reason=st.text())


@st.composite
def truncated_answers(draw: st.DrawFn) -> bytes:
    encoded = msgspec.json.encode(draw(SAMPLE_ANSWERS))
    return encoded[: draw(st.integers(min_value=0, max_value=len(encoded) - 1))]
