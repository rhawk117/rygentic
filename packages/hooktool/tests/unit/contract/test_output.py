import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_hooktool.contract.output import HookStdout, read_stdout

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet
    from rygentic_hooktool.contract.output import StdoutKind
    from rygentic_hooktool.json_object import JsonObject

OBJECTS = st.dictionaries(st.text(max_size=5), st.integers() | st.text(max_size=5), max_size=4)


@dataclass(slots=True, kw_only=True, frozen=True)
class RawStdout:
    name: str
    text: str
    kind: StdoutKind
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def raw_stdout_cases() -> pytest.MarkDecorator:
    blank = RawStdout(name='blank', text=' \n', kind='empty')
    text = RawStdout(name='plain-text', text='Branch: main\n', kind='text')
    array = RawStdout(name='array', text='[{"continue": false}]', kind='text')
    unfinished = RawStdout(name='unfinished-object', text='{"continue": ', kind='text')
    broken = RawStdout(name='braces-around-no-json', text='{not json}', kind='broken')
    progress = RawStdout(
        name='json-lines-that-set-no-field', text='{"a": 1}\n{"type": "progress"}', kind='text'
    )
    mixed = RawStdout(
        name='json-lines-with-an-output-field', text='{"a": 1}\n{"continue": false}', kind='broken'
    )
    cases = [blank, text, array, unfinished, broken, progress, mixed]
    return pytest.mark.parametrize('raw', [case.param for case in cases])


class TestReadStdout:
    @raw_stdout_cases()
    def test_stdout_is_read_by_the_documented_rules(self, raw: RawStdout) -> None:
        assert read_stdout(raw.text).kind == raw.kind

    @given(fields=OBJECTS, indent=st.none() | st.just(2))
    def test_one_object_is_read_on_one_line_or_several(
        self, fields: JsonObject, indent: int | None
    ) -> None:
        text = json.dumps(fields, indent=indent)

        assert read_stdout(f'\n{text}\n') == HookStdout(kind='json', fields=fields)
