"""The `validate` command."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.cli import report_check
from rygentic_core.files import plugin_texts, staged_files
from rygentic_core.findings import Verdict, count_level

from rygentic_hooktool.validate.checks import check_hooks
from rygentic_hooktool.validate.hooks_file import read_hooks_file
from rygentic_hooktool.validate.nodes import decode_hooks

if TYPE_CHECKING:
    import argparse
    from collections.abc import Iterable

    from rygentic_core.findings import Finding
    from rygentic_core.validator import PluginValidator

    from rygentic_hooktool.validate.hooks_file import HooksFile
    from rygentic_hooktool.validate.nodes import SchemaFinding


def is_reported(finding: Finding, schema_findings: Iterable[SchemaFinding]) -> bool:
    return any(f'{schema.where}: ' in finding.message for schema in schema_findings)


async def run_builtin(hooks_file: HooksFile, validator: PluginValidator) -> list[Finding]:
    texts = plugin_texts({'hooks/hooks.json': hooks_file.text_for_claude()})
    with staged_files(texts) as root:
        return await validator.validate(root, include_manifest=False)


async def validate_hooks(hooks_file: HooksFile, validator: PluginValidator) -> list[Finding]:
    decoded = decode_hooks(hooks_file.config)
    builtin = await run_builtin(hooks_file, validator)
    builtin_errored = count_level(builtin, 'error') > 0
    return [
        *(schema.finding for schema in decoded.findings),
        *(finding for finding in builtin if not is_reported(finding, decoded.findings)),
        *check_hooks(hooks_file, decoded, builtin_errored=builtin_errored),
    ]


@dataclass(slots=True, kw_only=True, frozen=True)
class HooksCheck:
    path: Path
    strict: bool
    validator: PluginValidator

    def run(self) -> Verdict:
        hooks_file = read_hooks_file(self.path)
        return Verdict(
            label=str(self.path),
            findings=tuple(asyncio.run(validate_hooks(hooks_file, self.validator))),
            strict=self.strict,
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateHandler:
    validator: PluginValidator

    def handle(self, arguments: argparse.Namespace) -> int:
        check = HooksCheck(
            path=arguments.hooks_file,
            strict=arguments.strict,
            validator=self.validator,
        )
        return report_check(check)


def configure_validate(parser: argparse.ArgumentParser, validator: PluginValidator) -> None:
    file_help = 'plugin hooks/hooks.json, or a settings file with a top-level hooks key'
    parser.add_argument('hooks_file', type=Path, metavar='HOOKS_FILE', help=file_help)
    parser.add_argument('--strict', action='store_true', help='exit 1 on warnings too')
    parser.set_defaults(handler=ValidateHandler(validator=validator))
