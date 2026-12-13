"""The `validate` command."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from rygentic_core.cli import report_check
from rygentic_core.findings import Verdict

from rygentic_agenttool.agent import read_agent_file, validate_agent

if TYPE_CHECKING:
    import argparse

    from rygentic_core.validator import PluginValidator


@dataclass(slots=True, kw_only=True, frozen=True)
class AgentCheck:
    path: Path
    strict: bool
    validator: PluginValidator

    def run(self) -> Verdict:
        agent = read_agent_file(self.path)
        return Verdict(
            label=self.path.name,
            findings=tuple(asyncio.run(validate_agent(agent, self.validator))),
            strict=self.strict,
        )


@dataclass(slots=True, kw_only=True, frozen=True)
class ValidateHandler:
    validator: PluginValidator

    def handle(self, arguments: argparse.Namespace) -> int:
        check = AgentCheck(
            path=arguments.agent_file,
            strict=arguments.strict,
            validator=self.validator,
        )
        return report_check(check)


def configure_validate(parser: argparse.ArgumentParser, validator: PluginValidator) -> None:
    parser.add_argument('agent_file', type=Path, metavar='FILE', help='agent .md file')
    parser.add_argument('--strict', action='store_true', help='exit 1 on warnings too')
    parser.set_defaults(handler=ValidateHandler(validator=validator))
