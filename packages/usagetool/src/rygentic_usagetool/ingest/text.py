"""Reads the text of a transcript line."""

import msgspec


class TextBlock(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    type: str | None = None
    text: str | None = None
    name: str | None = None
    input: object = None
    content: str | tuple[TextBlock, ...] | None = None


class TextMessage(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    content: str | tuple[TextBlock, ...] | None = None


class TextRow(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    message: TextMessage | None = None


TEXT_ROW_DECODER = msgspec.json.Decoder(TextRow)


def render_value(value: object) -> str:
    return value if isinstance(value, str) else msgspec.json.encode(value).decode()


def render_input(tool_input: object) -> str:
    if not isinstance(tool_input, dict):
        return render_value(tool_input)

    return '\n'.join(f'{name}: {render_value(value)}' for name, value in tool_input.items())


def render_block(block: TextBlock) -> str:
    if block.type == 'text':
        return block.text or ''

    if block.type == 'tool_use':
        return f'{block.name}\n{render_input(block.input)}'

    if block.type == 'tool_result':
        return render_content(block.content)

    return ''


def render_content(content: str | tuple[TextBlock, ...] | None) -> str:
    if isinstance(content, str):
        return content

    return '\n'.join(filter(None, map(render_block, content or ())))


def read_line_text(line: bytes) -> str:
    message = TEXT_ROW_DECODER.decode(line).message
    return render_content(message.content) if message else ''
