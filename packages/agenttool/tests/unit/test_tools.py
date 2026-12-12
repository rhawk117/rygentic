import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_agenttool.tools import KNOWN_TOOLS, is_known_tool, tool_entries

ENTRIES = st.lists(
    st.sampled_from(('Read', 'Bash(git status *)', 'Agent(worker, researcher)', 'mcp__a__*')),
    max_size=5,
)


def unknown_tool_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'entry',
        [
            pytest.param('Reed', id='misspelled'),
            pytest.param('read', id='lowercase'),
            pytest.param('github/pull_request_read', id='tool-of-another-host'),
            pytest.param('mcp__', id='mcp-without-a-server'),
        ],
    )


@given(entries=ENTRIES)
def test_a_comma_separated_list_reads_like_a_yaml_list(entries: list[str]) -> None:
    assert tool_entries(', '.join(entries)) == tool_entries(entries) == entries


@given(tool=st.sampled_from(sorted(KNOWN_TOOLS)), argument=st.text(max_size=8))
def test_a_known_tool_is_known_with_any_argument(tool: str, argument: str) -> None:
    assert is_known_tool(f'{tool}({argument})')


@given(reference=st.from_regex(r'mcp__[a-z]+(__([a-z_]+|\*))?', fullmatch=True))
def test_every_mcp_reference_is_known(reference: str) -> None:
    assert is_known_tool(reference)


@unknown_tool_cases()
def test_other_names_are_unknown(entry: str) -> None:
    assert not is_known_tool(entry)
