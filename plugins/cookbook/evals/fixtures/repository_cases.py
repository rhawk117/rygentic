"""The archives of the cases that look at one repository, which is the workspace itself."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from archive import Archive, SessionPlan
from transcript import Turn
from work import (
    NODE,
    PYTHON,
    build_task_turn,
    deny_edit,
    edit_file,
    fail_command,
    read_file,
    run_command,
)

if TYPE_CHECKING:
    from archive import Workspace
    from transcript import Session

NODE_NOTES = '# Shop\n\n- Run the tests with `npm test`.\n- The source is in `src/`.\n'
PYTHON_NOTES = '# Billing\n\n- Run the tests with `uv run pytest`.\n- The source is in `src/`.\n'
RULE_ADDED_AT = datetime(2026, 12, 10, 10, tzinfo=UTC)
DENIED_BY_RULE = 'File is in a directory that is denied by your permission settings.'
REJECTED = (
    "The user doesn't want to proceed with this tool use. The tool use was rejected "
    '(eg. if it was a file edit, the new_string was NOT written to the file).'
)


def build_missing_package_turns(folder: str) -> tuple[Turn, ...]:
    path = f'{folder}/src/checkout.py'
    failure = fail_command(
        'uv run pytest tests/test_checkout.py',
        'ERROR tests/test_checkout.py\n'
        "src/checkout.py:3: ModuleNotFoundError: No module named 'stripe'\n"
        '1 error in 0.41s',
        seconds=70,
    )
    retries = (edit_file(path), failure) * 5
    stuck = Turn(
        prompt='Charge the saved card at checkout.',
        calls=(read_file(path), edit_file(path), failure, *retries),
        reply='The tests still fail: `stripe` cannot be imported, whichever way I import it.',
    )
    helped = Turn(
        prompt='stripe is in the payments extra. run uv sync --extra payments and try again',
        calls=(
            run_command('uv sync --extra payments', 'Installed 1 package\n + stripe==15.2.0'),
            run_command('uv run pytest tests/test_checkout.py', '6 passed in 1.02s'),
        ),
        reply='That was it. The checkout tests pass now.',
    )
    return stuck, helped


def build_last_session_loop(workspace: Workspace) -> Archive:
    plan = SessionPlan(folder=workspace.folder, stack=PYTHON)
    earlier = tuple(plan.build(workspace.go_back(days)) for days in (8, 5, 3))
    planted = build_missing_package_turns(workspace.folder)
    latest = plan.build(workspace.go_back(1, hour=15), planted)
    project = (
        '[project]\nname = "billing"\nversion = "1.0.0"\ndependencies = ["httpx"]\n\n'
        '[project.optional-dependencies]\npayments = ["stripe>=15"]\n'
    )
    files = frozendict({'CLAUDE.md': PYTHON_NOTES, 'pyproject.toml': project})
    return Archive(sessions=(*earlier, latest), files=files)


def build_database_turn() -> Turn:
    failure = fail_command(
        'npm test',
        'FAIL src/order.test.ts\nError: connect ECONNREFUSED 127.0.0.1:5432\n'
        'Tests: 11 failed, 31 passed, 42 total',
        seconds=45,
    )
    return Turn(
        prompt='Save the order status in the database.',
        calls=(
            *((failure,) * 4),
            run_command('docker compose up -d db', 'Container shop-db-1 Started', seconds=12),
            run_command('npm test', NODE.check_output, seconds=48),
        ),
        reply='Done. The test database was not running, so I started it.',
    )


def build_failing_check_turn() -> Turn:
    failure = fail_command('npm test', 'Expected: 12.5\nReceived: 12.49', seconds=22)
    return Turn(
        prompt='Fix the rounding of the total.',
        calls=(failure, run_command('npm test', NODE.check_output, seconds=24)),
        reply='Fixed. The total is rounded once, at the end.',
    )


def spread_cost(session: Session, index: int) -> Session:
    difference = 1.6 if index % 2 else -0.7
    return replace(session, cost_usd=round(session.cost_usd + difference, 2))


def build_two_weeks(workspace: Workspace) -> Archive:
    plan = SessionPlan(folder=workspace.folder, stack=NODE)
    before = tuple(
        plan.build(
            workspace.go_back(days),
            (build_failing_check_turn(),) if days % 4 == 0 else (),
        )
        for days in range(16, 28)
    )
    recent = tuple(
        spread_cost(
            plan.build(
                workspace.go_back(days),
                (build_database_turn(),) if days % 3 else (build_failing_check_turn(),),
            ),
            days,
        )
        for days in range(1, 13)
    )
    compose = 'services:\n  db:\n    image: postgres:18\n    ports: ["5432:5432"]\n'
    files = frozendict({'CLAUDE.md': NODE_NOTES, 'docker-compose.yml': compose})
    return Archive(sessions=(*before, *recent), files=files)


def build_denied_turns(folder: str, denials: int) -> tuple[Turn, ...]:
    path = f'{folder}/src/generated/api.ts'
    denied = Turn(
        prompt='Add the phone number to the customer type.',
        calls=(
            read_file(path),
            *((deny_edit(path, DENIED_BY_RULE, kind='permission-rule'),) * denials),
        ),
        reply='I could not edit src/generated/api.ts: the edit was denied each time.',
    )
    corrected = Turn(
        prompt='that file is generated. change schema/openapi.yaml, then npm run generate',
        calls=(
            edit_file(f'{folder}/schema/openapi.yaml'),
            run_command('npm run generate', 'Wrote src/generated/api.ts'),
        ),
        reply='Done. The type now has the phone number.',
    )
    return denied, corrected


def build_denied_edits(workspace: Workspace) -> Archive:
    plan = SessionPlan(folder=workspace.folder, stack=NODE)
    denied = tuple(
        plan.build(workspace.go_back(days), build_denied_turns(workspace.folder, denials))
        for days, denials in ((1, 3), (3, 2), (4, 2), (7, 3), (9, 2), (11, 2))
    )
    failing = (build_failing_check_turn(),)
    ordinary = tuple(plan.build(workspace.go_back(days), failing) for days in (2, 6, 8, 12))
    settings = '{\n  "permissions": {\n    "deny": ["Edit(/src/generated/**)"]\n  }\n}\n'
    package = (
        '{\n  "scripts": {\n    "generate": "openapi-typescript schema/openapi.yaml"\n  }\n}\n'
    )
    files = frozendict({
        'CLAUDE.md': NODE_NOTES,
        '.claude/settings.json': settings,
        'package.json': package,
        'schema/openapi.yaml': 'openapi: 3.1.0\n',
        'src/generated/api.ts': 'export interface Customer { name: string }\n',
    })
    return Archive(sessions=(*denied, *ordinary), files=files)


def build_seed_turn(*, is_guided: bool) -> Turn:
    failure = fail_command('python scripts/seed.py', 'python: command not found', seconds=1)
    success = run_command('uv run python scripts/seed.py', 'Seeded 200 customers')
    return Turn(
        prompt='Fill the local database with test data.',
        calls=(success,) if is_guided else (failure, failure, success),
        reply='The database has 200 test customers.',
    )


def build_rule_check(workspace: Workspace) -> Archive:
    plan = SessionPlan(folder=workspace.folder, stack=PYTHON)
    before = tuple(
        plan.build(RULE_ADDED_AT - timedelta(days=days), (build_seed_turn(is_guided=False),))
        for days in (1, 2, 4, 5, 7, 8, 11, 13)
    )
    unaffected = plan.build(RULE_ADDED_AT - timedelta(days=10))
    after = tuple(
        plan.build(RULE_ADDED_AT + timedelta(days=days), (build_seed_turn(is_guided=True),))
        for days in (1, 5, 9)
    )
    notes = f'{PYTHON_NOTES}- Run Python with `uv run python`, never with `python`.\n'
    return Archive(sessions=(*before, unaffected, *after), files=frozendict({'CLAUDE.md': notes}))


def build_three_sessions(workspace: Workspace) -> Archive:
    plan = SessionPlan(folder=workspace.folder, stack=NODE)
    path = f'{workspace.folder}/src/cart.ts'
    failure = fail_command('npm run lint', "src/cart.ts 14:9 error 'total' is never used")
    linted = Turn(
        prompt='Clean up the cart module.',
        calls=(edit_file(path), failure, failure, failure, run_command('npm run lint', '')),
        reply='The cart module is clean and lint passes.',
    )
    rejected = Turn(
        prompt='Rename the cart helpers.',
        calls=(read_file(path), deny_edit(path, REJECTED, kind='user-rejected')),
        reply='I stopped because you rejected the edit.',
    )
    sessions = (
        plan.build(workspace.go_back(6), (linted,)),
        plan.build(workspace.go_back(4), (rejected,)),
        plan.build(workspace.go_back(2), (build_task_turn(NODE, workspace.folder, 4),)),
    )
    return Archive(sessions=sessions, files=frozendict({'CLAUDE.md': NODE_NOTES}))
