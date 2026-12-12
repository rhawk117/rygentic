"""The `validate` command."""

import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.errors import CannotCheckError
from rygentic_core.findings import Verdict

from rygentic_skilltool.validate.skill import directory_name_of, validate_skill

if TYPE_CHECKING:
    import argparse

    from rygentic_core.validator import PluginValidator

COULD_NOT_CHECK = 2


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateHandler:
    validator: PluginValidator

    def handle(self, arguments: argparse.Namespace) -> int:
        skill_dir = arguments.skill_dir
        try:
            findings = asyncio.run(validate_skill(skill_dir, self.validator))
        except CannotCheckError as problem:
            print(f'error: {problem}', file=sys.stderr)
            return COULD_NOT_CHECK

        verdict = Verdict(
            label=directory_name_of(skill_dir),
            findings=tuple(findings),
            strict=arguments.strict,
        )
        print(verdict.render())
        return verdict.exit_code


def configure_validate(parser: argparse.ArgumentParser, validator: PluginValidator) -> None:
    parser.add_argument('skill_dir', type=Path, metavar='SKILL_DIR', help='skill directory')
    parser.add_argument('--strict', action='store_true', help='exit 1 on warnings too')
    parser.set_defaults(handler=ValidateHandler(validator=validator))
