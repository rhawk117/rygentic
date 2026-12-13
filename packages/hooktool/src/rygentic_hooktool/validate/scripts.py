"""Finds the scripts a command hook runs and checks that they exist."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from msgspec import UNSET
from rygentic_core.findings import error, warning

if TYPE_CHECKING:
    from rygentic_core.findings import Finding

    from rygentic_hooktool.validate.hooks_file import HooksFile
    from rygentic_hooktool.validate.schema import CommandHook

PLUGIN_ROOT_MARKER = '@CLAUDE_PLUGIN_ROOT@'
PROJECT_DIR_MARKER = '@CLAUDE_PROJECT_DIR@'
PLACEHOLDER = re.compile(r'"?\$\{?(CLAUDE_PLUGIN_ROOT|CLAUDE_PROJECT_DIR)\}?"?')
SCRIPT_SUFFIXES = ('.py', '.sh', '.ps1', '.js', '.mjs', '.cjs')
SCRIPT_REFERENCE = re.compile(
    r"""(?<![\w.-])([^\s"'`|;&<>]+\.(?:py|sh|ps1|[cm]?js))(?=$|[\s"'`|;&<>])""",
    re.IGNORECASE,
)


@dataclass(slots=True, kw_only=True, frozen=True)
class ScriptLocation:
    path: Path
    is_machine_specific: bool


def mark_roots(command: str) -> str:
    return PLACEHOLDER.sub(r'@\1@', command)


def script_references(hook: CommandHook) -> list[str]:
    if hook.args is UNSET:
        return [str(reference) for reference in SCRIPT_REFERENCE.findall(mark_roots(hook.command))]

    candidates = (hook.command, *hook.args)
    return [mark_roots(value) for value in candidates if value.lower().endswith(SCRIPT_SUFFIXES)]


def locate_below(root: Path | None, relative: str) -> ScriptLocation | None:
    if root is None:
        return None

    path = root.joinpath(relative.lstrip('/')).resolve()
    return ScriptLocation(path=path, is_machine_specific=False)


def locate_script(reference: str, hooks_file: HooksFile) -> ScriptLocation | None:
    if reference.startswith(PLUGIN_ROOT_MARKER):
        relative = reference.removeprefix(PLUGIN_ROOT_MARKER)
        return locate_below(hooks_file.plugin_root, relative)

    if reference.startswith(PROJECT_DIR_MARKER):
        relative = reference.removeprefix(PROJECT_DIR_MARKER)
        return locate_below(hooks_file.project_root, relative)

    path = Path(reference.replace('\\', '/'))
    if '$' in reference or '%' in reference or not path.is_absolute():
        return None

    return ScriptLocation(path=path, is_machine_specific=True)


def check_location(where: str, script: ScriptLocation) -> list[Finding]:
    if script.path.is_file():
        return []

    if script.path.exists():
        return [error(f'{where}: script path is not a file: {script.path}')]

    if script.is_machine_specific:
        return [
            warning(
                f'{where}: absolute script path {script.path} does not exist on this machine; '
                'it may be runtime-specific'
            )
        ]

    return [error(f'{where}: script not found at {script.path}')]


def check_scripts(where: str, hook: CommandHook, hooks_file: HooksFile) -> list[Finding]:
    references = script_references(hook)
    located = (locate_script(reference, hooks_file) for reference in references)
    return [
        finding
        for script in located
        if script is not None
        for finding in check_location(where, script)
    ]
