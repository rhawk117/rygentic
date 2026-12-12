from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_hooktool.events import EVENT_NAMES
from rygentic_hooktool.validate.nodes import decode_hooks

from packages.hooktool.tests.hooks import command_handler, hooks_on, on_bash

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


@dataclass(slots=True, kw_only=True, frozen=True)
class MalformedHooks:
    name: str
    hooks: object
    messages: list[str]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def malformed_hooks_cases() -> pytest.MarkDecorator:
    not_an_object = MalformedHooks(
        name='hooks-is-an-array',
        hooks=[],
        messages=['hooks: Expected `object`, got `array`'],
    )
    not_an_array = MalformedHooks(
        name='event-is-a-string',
        hooks={'PreToolUse': 'x'},
        messages=['hooks.PreToolUse: Expected `array`, got `str`'],
    )
    several = MalformedHooks(
        name='several-parts',
        hooks={
            'PreToolUse': [
                'x',
                {'matcher': 7, 'hooks': [{'type': 'bogus'}]},
                {'hooks': ['x', {'type': 'bogus'}, command_handler(bogus=1)]},
            ]
        },
        messages=[
            'hooks.PreToolUse.0: Expected `object`, got `str`',
            'hooks.PreToolUse.1: Expected `str`, got `int` - at `$.matcher`',
            'hooks.PreToolUse.2.hooks.0: Expected `object`, got `str`',
            "hooks.PreToolUse.2.hooks.1: Invalid value 'bogus' - at `$.type`",
            'hooks.PreToolUse.2.hooks.2: Object contains unknown field `bogus`',
        ],
    )
    return pytest.mark.parametrize(
        'malformed', [not_an_object.param, not_an_array.param, several.param]
    )


class TestDecodeHooks:
    beside_a_bad_one = on_bash('x', command_handler())
    not_an_event = hooks_on('notAnEvent', command_handler())

    @malformed_hooks_cases()
    def test_each_malformed_part_is_one_error(self, malformed: MalformedHooks) -> None:
        findings = [schema.finding for schema in decode_hooks({'hooks': malformed.hooks}).findings]

        assert [found.message for found in findings] == malformed.messages
        assert {found.level for found in findings} == {'error'}

    def test_a_valid_handler_beside_a_bad_one_is_kept(self) -> None:
        events = decode_hooks({'hooks': self.beside_a_bad_one}).events or ()

        assert [
            handler.where
            for event in events
            for group in event.groups
            for handler in group.handlers
        ] == ['hooks.PreToolUse.0.hooks.1']

    @given(event=st.sampled_from(sorted(EVENT_NAMES)))
    def test_every_event_is_known_in_its_own_case_only(self, event: str) -> None:
        camel_case = f'{event[0].lower()}{event[1:]}'

        assert decode_hooks({'hooks': hooks_on(event)}).findings == ()
        assert [
            (schema.finding.level, f'spell it {event}' in schema.finding.message)
            for schema in decode_hooks({'hooks': hooks_on(camel_case)}).findings
        ] == [('error', True)]

    def test_a_name_that_is_no_event_in_any_case_is_a_warning(self) -> None:
        findings = decode_hooks({'hooks': self.not_an_event}).findings

        assert [schema.finding.level for schema in findings] == ['warning']

    def test_a_file_without_hooks_has_no_events(self) -> None:
        assert decode_hooks({'model': 'x'}).events is None
        assert decode_hooks(None).events is None
