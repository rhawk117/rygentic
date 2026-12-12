from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_ruletool.files import Import

from packages.ruletool.tests.rules import instruction_file

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


@dataclass(slots=True, kw_only=True, frozen=True)
class ImportingText:
    name: str
    text: str
    imports: tuple[Import, ...] = ()
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def importing_text_cases() -> pytest.MarkDecorator:
    agents = Import(line=1, target='AGENTS.md')
    alone = ImportingText(name='alone', text='@AGENTS.md\n', imports=(agents,))
    sentence = ImportingText(
        name='end-of-a-sentence',
        text='See @AGENTS.md.\n',
        imports=(agents,),
        marks=(pytest.mark.regression,),
    )
    two = ImportingText(
        name='two-on-a-later-line',
        text='# P\n\n@docs/a.md and @~/b.md\n',
        imports=(Import(line=3, target='docs/a.md'), Import(line=3, target='~/b.md')),
    )
    code_span = ImportingText(name='code-span', text='Write `see @README.md` for it.\n')
    fence = ImportingText(name='fence', text='```\n@docs/x.md\n```\n')
    address = ImportingText(name='mail-address', text='Ask team@example.com\n')
    spaces = ImportingText(
        name='escaped-space',
        text='See @Design\\ Docs/api.md here\n',
        imports=(Import(line=1, target='Design Docs/api.md'),),
        marks=(pytest.mark.regression,),
    )
    cases = [alone, sentence, two, code_span, fence, address, spaces]
    return pytest.mark.parametrize('importing', [case.param for case in cases])


class TestInstructionFile:
    @importing_text_cases()
    def test_imports_are_found_outside_code(self, importing: ImportingText) -> None:
        entry = instruction_file('CLAUDE.md', importing.text)

        assert tuple(entry.imports) == importing.imports

    def test_only_the_named_files_are_not_rules(self) -> None:
        assert instruction_file('.claude/rules/CLAUDE.md', '').is_rule
        assert not instruction_file('.claude/AGENTS.md', '').is_rule
