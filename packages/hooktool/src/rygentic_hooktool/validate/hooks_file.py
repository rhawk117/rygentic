"""Reads a plugin hooks file or a settings file."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import msgspec
from rygentic_core.files import read_text_file

from rygentic_hooktool.errors import HooksFileMissingError, HooksKeyMissingError, NotAnObjectError
from rygentic_hooktool.json_object import decode_object

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_hooktool.json_object import JsonObject


@dataclass(slots=True, kw_only=True, frozen=True)
class HooksFile:
    path: Path
    text: str
    config: JsonObject | None

    @property
    def has_plugin_shape(self) -> bool:
        return self.path.name == 'hooks.json'

    @property
    def plugin_root(self) -> Path | None:
        directory = self.path.resolve().parent
        return directory.parent if directory.name == 'hooks' else None

    @property
    def project_root(self) -> Path | None:
        directory = self.path.resolve().parent
        return directory.parent if directory.name == '.claude' else None

    def text_for_claude(self) -> str:
        if self.has_plugin_shape:
            return self.text

        if self.config is None:
            raise NotAnObjectError(path=self.path)

        if 'hooks' not in self.config:
            raise HooksKeyMissingError(path=self.path)

        return msgspec.json.encode({'hooks': self.config['hooks']}).decode()


def read_hooks_file(path: Path) -> HooksFile:
    if not path.is_file():
        raise HooksFileMissingError(path=path)

    text = read_text_file(path)
    return HooksFile(path=path, text=text, config=decode_object(text))
