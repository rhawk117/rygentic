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


class BlockingError(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    blocking_error: str | None = None


class TextAttachment(msgspec.Struct, frozen=True, kw_only=True, gc=False, rename='camel'):
    hook_name: str | None = None
    blocking_error: BlockingError | str | None = None


class TextRow(msgspec.Struct, frozen=True, kw_only=True, gc=False):
    message: TextMessage | None = None
    attachment: TextAttachment | None = None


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


def render_block_reason(attachment: TextAttachment) -> str:
    error = attachment.blocking_error
    reason = error.blocking_error if isinstance(error, BlockingError) else error
    return '\n'.join(filter(None, (attachment.hook_name, reason)))


def read_line_text(line: bytes) -> str:
    row = TEXT_ROW_DECODER.decode(line)
    if row.attachment:
        return render_block_reason(row.attachment)

    return render_content(row.message.content) if row.message else ''
