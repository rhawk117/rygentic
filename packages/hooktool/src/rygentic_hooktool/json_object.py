"""Reads JSON text that has to be one object."""

import msgspec

type JsonObject = dict[str, object]


def decode_object(text: str) -> JsonObject | None:
    try:
        return msgspec.json.decode(text, type=dict[str, object])
    except msgspec.DecodeError:
        return None
