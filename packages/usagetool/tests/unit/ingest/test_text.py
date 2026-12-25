import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.ingest.text import read_line_text

from packages.usagetool.tests.transcripts import build_prompt, build_system, encode_lines


def read_content_text(content: object) -> str:
    (line,) = encode_lines(build_prompt('p1', content))
    return read_line_text(line)


def block_text_cases() -> pytest.MarkDecorator:
    text = {'type': 'text', 'text': 'found'}
    result = {'type': 'tool_result', 'content': [text]}
    call = {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'ls', 'timeout': 5}}
    bare = {'type': 'tool_use', 'name': 'Echo', 'input': ['a']}
    return pytest.mark.parametrize(
        ('block', 'expected'),
        [
            pytest.param(text, 'found', id='text'),
            pytest.param(result, 'found', id='result-of-blocks'),
            pytest.param({'type': 'tool_result', 'content': 'done'}, 'done', id='result-of-text'),
            pytest.param(call, 'Bash\ncommand: ls\ntimeout: 5', id='call-with-named-input'),
            pytest.param(bare, 'Echo\n["a"]', id='call-with-other-input'),
            pytest.param({'type': 'image'}, '', id='other-block'),
        ],
    )


@block_text_cases()
def test_a_block_gives_its_text(block: dict[str, object], expected: str) -> None:
    assert read_content_text([block]) == expected


@given(content=st.text())
def test_plain_content_is_the_text(content: str) -> None:
    assert read_content_text(content) == content


@given(texts=st.lists(st.text()))
def test_text_blocks_are_joined_without_the_empty_ones(texts: list[str]) -> None:
    blocks = [{'type': 'text', 'text': text} for text in texts]

    assert read_content_text(blocks) == '\n'.join(filter(None, texts))


def test_a_line_without_a_message_has_no_text() -> None:
    assert read_line_text(msgspec.json.encode(build_system('compact_boundary'))) == ''
