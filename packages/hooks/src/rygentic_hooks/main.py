"""Answers one Claude Code hook event, read as JSON from standard input."""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, get_args

import msgspec

from rygentic_hooks.chain import HookChain, HookRouter
from rygentic_hooks.claude import HookEvent, PostToolUse, PreToolUse, Stop
from rygentic_hooks.errors import HooksError
from rygentic_hooks.post_tool_use import DiagnoseHandler, FormatHandler
from rygentic_hooks.pre_tool_use import SuppressionHandler
from rygentic_hooks.stop import ReminderHandler
from rygentic_hooks.toolchain import Toolchain

if TYPE_CHECKING:
    from collections.abc import Sequence


def create_hook_router(project_dir: Path) -> HookRouter:
    toolchain = Toolchain(project_dir=project_dir)
    return HookRouter().mount({
        'PreToolUse': HookChain(payload_type=PreToolUse, handlers=(SuppressionHandler(),)),
        'PostToolUse': HookChain(
            payload_type=PostToolUse,
            handlers=(FormatHandler(toolchain=toolchain), DiagnoseHandler(toolchain=toolchain)),
        ),
        'Stop': HookChain(payload_type=Stop, handlers=(ReminderHandler(toolchain=toolchain),)),
    })


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='rygentic-hooks', description=__doc__, exit_on_error=False
    )
    parser.add_argument('event', choices=get_args(HookEvent.__value__))
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    router = create_hook_router(Path(os.getenv('CLAUDE_PROJECT_DIR', '.')).resolve())
    try:
        event = create_parser().parse_args(argv).event
        response = asyncio.run(router.dispatch(event, sys.stdin.buffer.read()))
    except (argparse.ArgumentError, msgspec.DecodeError, HooksError) as error:
        print(f'rygentic-hooks: {error}', file=sys.stderr)
        return 1

    if response:
        sys.stdout.buffer.write(msgspec.json.encode(response))

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
