"""The `validate` command."""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.cli import report_check
from rygentic_core.findings import Verdict

from rygentic_ruletool.audit import audit_files
from rygentic_ruletool.errors import TargetMissingError
from rygentic_ruletool.files import find_instruction_files
from rygentic_ruletool.rule import check_rule_file

if TYPE_CHECKING:
    import argparse

    from rygentic_core.findings import Finding


def check_target(path: Path) -> list[Finding]:
    if path.is_dir():
        return audit_files(find_instruction_files(path))

    if not path.is_file():
        raise TargetMissingError(path=path)

    return check_rule_file(path)


@dataclass(slots=True, kw_only=True, frozen=True)
class InstructionCheck:
    path: Path
    strict: bool

    def run(self) -> Verdict:
        return Verdict(
            label=self.path.resolve().name,
            findings=tuple(check_target(self.path)),
            strict=self.strict,
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateHandler:
    def handle(self, arguments: argparse.Namespace) -> int:
        return report_check(InstructionCheck(path=arguments.path, strict=arguments.strict))


def configure_validate(parser: argparse.ArgumentParser) -> None:
    path_help = 'a rule .md file, or a project directory that holds CLAUDE.md and .claude/rules'
    parser.add_argument('path', type=Path, metavar='PATH', help=path_help)
    parser.add_argument('--strict', action='store_true', help='exit 1 on warnings too')
    parser.set_defaults(handler=ValidateHandler())
