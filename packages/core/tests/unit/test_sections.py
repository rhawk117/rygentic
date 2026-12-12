from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_core.findings import error
from rygentic_core.sections import SectionLayout, check_sections

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

LAYOUT = SectionLayout(required=('role', 'rules', 'output'), optional=frozenset({'notes'}))


def section_text(*names: str) -> str:
    return ''.join(f'<{name}>\nText.\n</{name}>\n\n' for name in names)


COMPLETE = section_text(*LAYOUT.required)


@dataclass(slots=True, kw_only=True, frozen=True)
class FlawedBody:
    name: str
    body: str
    message: str
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def broken_structure_cases() -> pytest.MarkDecorator:
    closed_early = FlawedBody(
        name='closed-before-it-opens',
        body=f'</rules>\n{COMPLETE}',
        message='line 1 closes </rules> but the open section is <none>',
    )
    wrong_close = FlawedBody(
        name='closed-by-another-name',
        body=COMPLETE.replace('</role>', '</rules>', 1),
        message='line 3 closes </rules> but the open section is <role>',
    )
    never_closed = FlawedBody(
        name='never-closed',
        body=f'{COMPLETE}<notes>\n',
        message='<notes> is never closed',
    )
    repeated = FlawedBody(
        name='repeated',
        body=section_text('role', 'rules', 'rules', 'output'),
        message='a required section appears more than once',
    )
    wrapped = FlawedBody(
        name='root-wrapper',
        body=f'<prompt>\n{COMPLETE}</prompt>\n',
        message='wrapped in a single root element <prompt>',
    )
    return pytest.mark.parametrize(
        'flawed',
        [closed_early.param, wrong_close.param, never_closed.param, repeated.param, wrapped.param],
    )


def doubtful_markup_cases() -> pytest.MarkDecorator:
    stray = FlawedBody(
        name='stray-tag',
        body=f'{COMPLETE}<widget>x</widget>\n',
        message='<widget> is not a section tag',
    )
    bare = FlawedBody(
        name='bare-less-than',
        body=f'{COMPLETE}Use a < b here.\n',
        message='not strictly parseable',
    )
    doctype = FlawedBody(
        name='doctype',
        body=f'{COMPLETE}<!DOCTYPE foo>\n',
        message='declarations are not supported',
    )
    return pytest.mark.parametrize('flawed', [stray.param, bare.param, doctype.param])


def well_formed_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'body',
        [
            pytest.param(COMPLETE, id='required-sections'),
            pytest.param(section_text('role', 'notes', 'rules', 'output'), id='optional-section'),
            pytest.param(f'{COMPLETE}Tom & Jerry &amp; co.\n', id='ampersands'),
        ],
    )


class TestCheckSections:
    @well_formed_cases()
    def test_a_well_formed_body_has_no_findings(self, body: str) -> None:
        assert check_sections(body, LAYOUT) == []

    @broken_structure_cases()
    def test_a_broken_structure_is_an_error(self, flawed: FlawedBody) -> None:
        findings = check_sections(flawed.body, LAYOUT)
        errors = [found.message for found in findings if found.level == 'error']

        assert flawed.message in '\n'.join(errors)

    @doubtful_markup_cases()
    def test_markup_that_may_be_intended_is_one_warning(self, flawed: FlawedBody) -> None:
        findings = check_sections(flawed.body, LAYOUT)

        assert [found.level for found in findings] == ['warning']
        assert flawed.message in findings[0].message

    @given(names=st.permutations(LAYOUT.required))
    def test_only_the_layout_order_is_accepted(self, names: list[str]) -> None:
        in_order = tuple(names) == LAYOUT.required

        assert (check_sections(section_text(*names), LAYOUT) == []) is in_order

    def test_tags_shown_as_code_are_not_sections(self) -> None:
        body = f'{COMPLETE}`<role>`\n\n```xml\n<role>\n```\n'

        assert all(found.level != 'error' for found in check_sections(body, LAYOUT))

    def test_every_missing_section_is_named(self) -> None:
        assert check_sections('Text.\n', LAYOUT) == [
            error(f'required section <{name}> is missing') for name in LAYOUT.required
        ]
