"""The `validate` command."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.cli import report_check
from rygentic_core.findings import Verdict

from rygentic_skilltool.validate.skill import directory_name_of, validate_skill

if TYPE_CHECKING:
    import argparse

    from rygentic_core.validator import PluginValidator


@dataclass(slots=True, kw_only=True, frozen=True)
class SkillCheck:
    skill_dir: Path
    strict: bool
    validator: PluginValidator

    def run(self) -> Verdict:
        return Verdict(
            label=directory_name_of(self.skill_dir),
            findings=tuple(asyncio.run(validate_skill(self.skill_dir, self.validator))),
            strict=self.strict,
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateHandler:
    validator: PluginValidator

    def handle(self, arguments: argparse.Namespace) -> int:
        check = SkillCheck(
            skill_dir=arguments.skill_dir,
            strict=arguments.strict,
            validator=self.validator,
        )
        return report_check(check)


def configure_validate(parser: argparse.ArgumentParser, validator: PluginValidator) -> None:
    parser.add_argument('skill_dir', type=Path, metavar='SKILL_DIR', help='skill directory')
    parser.add_argument('--strict', action='store_true', help='exit 1 on warnings too')
    parser.set_defaults(handler=ValidateHandler(validator=validator))
