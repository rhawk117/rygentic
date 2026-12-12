from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_agenttool.text import parse_agent_text
from rygentic_core.frontmatter import FrontmatterBlock

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


@dataclass(slots=True, kw_only=True, frozen=True)
class DescriptionLine:
    name: str
    source: str
    description: str
    warned: bool
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def description_cases() -> pytest.MarkDecorator:
    rejected = DescriptionLine(
        name='yaml-rejects-it',
        source='Reviews code. Use when: asked',
        description='Reviews code. Use when: asked',
        warned=True,
    )
    read = DescriptionLine(
        name='yaml-reads-it',
        source='Reviews code, see http://x.y',
        description='Reviews code, see http://x.y',
        warned=True,
    )
    quoted = DescriptionLine(
        name='quoted',
        source='"Reviews code. Use when: asked"',
        description='Reviews code. Use when: asked',
        warned=False,
    )
    plain = DescriptionLine(
        name='no-colon',
        source='Reviews code',
        description='Reviews code',
        warned=False,
    )
    return pytest.mark.parametrize('line', [rejected.param, read.param, quoted.param, plain.param])


def line_end_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'end', [pytest.param('\n', id='lf'), pytest.param('\r\n', id='crlf')]
    )


class TestParseAgentText:
    @line_end_cases()
    @description_cases()
    def test_the_description_is_read_whole(self, line: DescriptionLine, end: str) -> None:
        block = FrontmatterBlock(
            opening=f'---{end}',
            frontmatter=f'name: demo{end}description: {line.source}{end}tools: Read{end}',
            closing=f'---{end}',
            body='Text.',
        )

        agent = parse_agent_text(block)

        assert agent.unquoted_colon is line.warned
        assert agent.markdown.fields == {
            'name': 'demo',
            'description': line.description,
            'tools': 'Read',
        }

    def test_yaml_that_stays_invalid_is_reported(self) -> None:
        block = FrontmatterBlock(
            opening='---\n',
            frontmatter='description: a: b\ntools: [open\n',
            closing='---\n',
            body='',
        )

        assert parse_agent_text(block).markdown.yaml_problem is not None
