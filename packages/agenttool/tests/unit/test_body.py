from rygentic_agenttool.body import AGENT_LAYOUT, check_body
from rygentic_core.findings import error

from packages.agenttool.tests.agents import BODY


class TestCheckBody:
    def test_the_required_sections_are_enough(self) -> None:
        assert check_body(BODY) == []

    def test_optional_sections_are_not_stray_tags(self) -> None:
        optional = ''.join(f'<{name}>\nx\n</{name}>\n' for name in sorted(AGENT_LAYOUT.optional))

        assert check_body(f'{BODY}{optional}') == []

    def test_an_empty_body_is_only_reported_as_empty(self) -> None:
        assert check_body('\n') == [error("the body is empty; it is the agent's system prompt")]

    def test_a_demand_for_a_model_is_a_warning(self) -> None:
        findings = check_body(f'{BODY}MODEL REQUIREMENT: run on opus.\n')

        assert [found.level for found in findings] == ['warning']
        assert 'model-requirement directive' in findings[0].message
