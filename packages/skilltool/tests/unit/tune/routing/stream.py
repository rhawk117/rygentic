"""Lines of the JSON stream a headless Claude Code session prints."""

import msgspec

type Event = dict[str, object]


def init_event(*skills: str) -> Event:
    return {'type': 'system', 'subtype': 'init', 'skills': list(skills)}


def tool_call(name: str, **arguments: object) -> Event:
    block = {'type': 'tool_use', 'name': name, 'input': arguments}
    return {'type': 'assistant', 'message': {'content': [block]}}


def result_event(subtype: str, *, is_error: bool = False, result: str = '') -> Event:
    return {'type': 'result', 'subtype': subtype, 'is_error': is_error, 'result': result}


def stream_lines(*events: Event) -> str:
    return '\n'.join(msgspec.json.encode(event).decode() for event in events)
