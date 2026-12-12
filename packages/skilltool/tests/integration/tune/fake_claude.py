"""A stand-in for `claude -p`: it loads every staged skill that shares a word with the request."""

import os
import re
import sys
import time
from pathlib import Path

import msgspec

REQUIRED_FLAGS = frozenset((
    '-p',
    '--setting-sources',
    'project',
    '--strict-mcp-config',
    '--no-session-persistence',
    '--permission-prompts',
    'none',
    '--max-turns',
    '1',
    '--tools',
    'Skill',
    '--output-format',
    'stream-json',
    '--verbose',
))
BUILTIN_SKILLS = ('code-review', 'debug')
STOPWORDS = frozenset(('a', 'an', 'and', 'for', 'i', 'is', 'my', 'the', 'this', 'to', 'use'))
HANG_SECONDS = 30
EXIT_FAILED = 1
EXIT_REFUSED = 3
AUTH_ERROR = 'Invalid API key · Please run /login'

type Event = dict[str, object]


class FakeBehavior(msgspec.Struct, frozen=True, kw_only=True):
    crash_on: str | None = None
    hang_on: str | None = None
    signed_out: bool = False
    lists_staged_skills: bool = True
    session_log: str | None = None


class StubFrontmatter(msgspec.Struct, frozen=True, kw_only=True):
    description: str


def words(text: str) -> frozenset[str]:
    return frozenset(re.findall(r'[a-z_]+', text.lower())) - STOPWORDS


def staged_description(skill_file: Path) -> str:
    header = skill_file.read_text(encoding='utf-8').split('---')[1]
    return msgspec.yaml.decode(header, type=StubFrontmatter).description


def staged_descriptions(project: Path) -> dict[str, str]:
    skill_files = sorted(project.glob('.claude/skills/*/SKILL.md'))
    return {path.parent.name: staged_description(path) for path in skill_files}


def emit(event: Event) -> None:
    print(msgspec.json.encode(event).decode())


def skill_call(name: str) -> Event:
    block = {'type': 'tool_use', 'name': 'Skill', 'input': {'skill': name}}
    return {'type': 'assistant', 'message': {'content': [block]}}


def matches(marker: str | None, request: str) -> bool:
    return marker is not None and marker in request


def route(behavior: FakeBehavior, request: str) -> int:
    staged = staged_descriptions(Path.cwd())
    visible = staged if behavior.lists_staged_skills else {}
    emit({'type': 'system', 'subtype': 'init', 'skills': [*BUILTIN_SKILLS, *visible]})
    loaded = [name for name, text in staged.items() if words(text) & words(request)]
    for name in loaded:
        emit(skill_call(name))

    subtype = 'error_max_turns' if loaded else 'success'
    emit({'type': 'result', 'subtype': subtype, 'is_error': bool(loaded), 'result': ''})
    return int(bool(loaded))


def run_session(behavior: FakeBehavior, request: str) -> int:
    if behavior.session_log is not None:
        log = Path(behavior.session_log).joinpath(str(os.getpid()))
        log.write_text(request, encoding='utf-8')

    if behavior.signed_out:
        emit({'type': 'result', 'subtype': 'success', 'is_error': True, 'result': AUTH_ERROR})
        return EXIT_FAILED

    if matches(behavior.crash_on, request):
        print('Error: simulated crash', file=sys.stderr)
        return EXIT_FAILED

    if matches(behavior.hang_on, request):
        time.sleep(HANG_SECONDS)

    return route(behavior, request)


def main(argv: list[str]) -> int:
    encoded_behavior, *flags = argv
    if not REQUIRED_FLAGS.issubset(flags):
        return EXIT_REFUSED

    behavior = msgspec.json.decode(encoded_behavior, type=FakeBehavior)
    return run_session(behavior, sys.stdin.read())


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
