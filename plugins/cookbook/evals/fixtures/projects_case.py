"""The archive of the case that looks at every project: four repositories, one real time sink."""

from dataclasses import replace
from typing import TYPE_CHECKING

from archive import Archive, SessionPlan
from transcript import Turn
from work import (
    NODE,
    PYTHON,
    TERRAFORM,
    deny_edit,
    edit_file,
    fail_command,
    run_command,
)

if TYPE_CHECKING:
    from archive import Workspace
    from transcript import Session

PROJECTS = '/home/dev/projects'
REJECTED = "The user doesn't want to proceed with this tool use. The tool use was rejected."


def build_locked_state_turn() -> Turn:
    failure = fail_command(
        'terraform plan -out plan.bin',
        'Error: Error acquiring the state lock\n'
        'Lock Info: Operation: OperationTypeApply, Who: ci@runner-7',
        seconds=290,
    )
    return Turn(
        prompt='Plan the network change.',
        calls=(
            *((failure,) * 5),
            run_command('terraform plan -out plan.bin', 'Plan: 2 to add, 1 to change', seconds=140),
        ),
        reply='The plan is ready. The state was locked by a CI run until now.',
    )


def build_churn_turn(folder: str) -> Turn:
    return Turn(
        prompt='Rework the invoice layout until it matches the design.',
        calls=(edit_file(f'{folder}/src/invoice.py'),) * 16,
        reply='The invoice matches the design now.',
    )


def build_rejected_turn(folder: str) -> Turn:
    denied = deny_edit(f'{folder}/src/search.ts', REJECTED, kind='user-rejected')
    return Turn(
        prompt='Reword the search page.',
        calls=(denied,) * 5,
        reply='You rejected each wording, so I left the page as it was.',
    )


def build_infra_sessions(workspace: Workspace) -> tuple[Session, ...]:
    plan = SessionPlan(folder=f'{PROJECTS}/infra', stack=TERRAFORM)
    return tuple(
        plan.build(workspace.go_back(days), (build_locked_state_turn(),))
        for days in (1, 3, 5, 8, 10, 12)
    )


def build_billing_sessions(workspace: Workspace) -> tuple[Session, ...]:
    plan = SessionPlan(folder=f'{PROJECTS}/billing', stack=PYTHON)
    turns = (build_churn_turn(plan.folder),)
    sessions = tuple(
        plan.build(workspace.go_back(days, hour=13), turns) for days in (1, 2, 4, 6, 7, 9, 11, 13)
    )
    return tuple(replace(session, cost_usd=session.cost_usd + 11) for session in sessions)


def build_docs_sessions(workspace: Workspace) -> tuple[Session, ...]:
    plan = SessionPlan(folder=f'{PROJECTS}/docs-site', stack=NODE)
    turns = (build_rejected_turn(plan.folder),)
    return tuple(
        plan.build(workspace.go_back(days, hour=16), turns) for days in (2, 3, 6, 7, 10, 12)
    )


def build_all_projects(workspace: Workspace) -> Archive:
    shop = SessionPlan(folder=f'{PROJECTS}/shop', stack=NODE)
    shop_sessions = tuple(shop.build(workspace.go_back(days, hour=18)) for days in range(2, 10))
    sessions = (
        *shop_sessions,
        *build_infra_sessions(workspace),
        *build_billing_sessions(workspace),
        *build_docs_sessions(workspace),
    )
    return Archive(sessions=sessions)
