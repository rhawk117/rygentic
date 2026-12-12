import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_ruletool.body import LINE_LIMIT, check_body

from packages.ruletool.tests.rules import SECTIONS, write_sections


def required_section_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'missing', [pytest.param(section, id=section) for section in SECTIONS]
    )


class TestCheckBody:
    marker = st.sampled_from(('IMPORTANT', 'ALWAYS', 'NEVER', 'MUST'))
    long_text = 'filler\n' * LINE_LIMIT

    def list_messages(self, body: str) -> list[tuple[str, str]]:
        return [(found.level, found.message) for found in check_body(body)]

    def test_the_sections_of_a_rule_are_accepted(self) -> None:
        assert check_body(write_sections()) == []
        assert check_body(write_sections(('scope', 'rationale', *SECTIONS[1:]))) == []

    @required_section_cases()
    def test_each_section_is_required(self, missing: str) -> None:
        body = write_sections(name for name in SECTIONS if name != missing)

        assert self.list_messages(body) == [('error', f'required section <{missing}> is missing')]

    @given(markers=st.lists(marker))
    def test_one_emphasis_marker_is_enough(self, markers: list[str]) -> None:
        findings = self.list_messages(f'{write_sections()}{" ".join(markers)}')

        expected = [f'{len(markers)} emphasis markers'] if len(markers) > 1 else []
        assert [message.partition(' (')[0] for _, message in findings] == expected

    def test_a_long_body_is_a_warning(self) -> None:
        findings = self.list_messages(f'{write_sections()}{self.long_text}')

        assert [level for level, _ in findings] == ['warning']
        assert 'lines; this loads whenever the rule applies' in findings[0][1]
