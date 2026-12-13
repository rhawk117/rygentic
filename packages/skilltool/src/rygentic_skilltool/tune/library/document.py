"""A SKILL.md file split so its description can be replaced and nothing else."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Self

import msgspec
import yaml
from rygentic_core.frontmatter import split_frontmatter

from rygentic_skilltool.tune.errors import MissingFrontmatterError

if TYPE_CHECKING:
    from pathlib import Path

    from rygentic_core.frontmatter import FrontmatterBlock

type Fields = dict[str, object]


class SkillFrontmatter(msgspec.Struct, frozen=True, kw_only=True):
    name: str
    description: str
    when_to_use: str = ''


@dataclass(slots=True, kw_only=True, frozen=True)
class SkillDocument:
    path: Path
    block: FrontmatterBlock

    def render(self) -> str:
        return self.block.render()

    def read_fields(self) -> Fields:
        return self.decode(dict[str, object])

    def read_frontmatter(self) -> SkillFrontmatter:
        return self.decode(SkillFrontmatter)

    def decode[T](self, shape: type[T]) -> T:
        try:
            return msgspec.yaml.decode(self.block.frontmatter, type=shape)
        except msgspec.DecodeError as problem:
            raise MissingFrontmatterError(path=self.path) from problem

    def find_description(self) -> yaml.Node | None:
        root = yaml.compose(self.block.frontmatter)
        if not isinstance(root, yaml.MappingNode):
            return None

        values = (
            value
            for key, value in root.value
            if isinstance(value, yaml.Node) and key.value == 'description'
        )
        return next(values, None)

    def with_description(self, description: str) -> Self:
        node = self.find_description()
        if node is None or node.start_mark is None or node.end_mark is None:
            raise MissingFrontmatterError(path=self.path)

        source = self.block.frontmatter
        start = node.start_mark.index
        end = node.end_mark.index
        line_end = source[start:end].removeprefix(source[start:end].rstrip('\r\n'))
        quoted = msgspec.json.encode(description).decode()
        frontmatter = ''.join((source[:start], quoted, line_end, source[end:]))
        return replace(self, block=replace(self.block, frontmatter=frontmatter))


def parse_skill_document(path: Path, text: str) -> SkillDocument:
    if not (block := split_frontmatter(text)):
        raise MissingFrontmatterError(path=path)

    return SkillDocument(path=path, block=block)
