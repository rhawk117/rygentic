"""Ordinary calls and turns, so that the planted trouble of a case sits among normal work."""

from dataclasses import dataclass

from transcript import Call, Turn


@dataclass(slots=True, kw_only=True, frozen=True)
class Task:
    prompt: str
    path: str


@dataclass(slots=True, kw_only=True, frozen=True)
class Stack:
    check: str
    check_output: str
    tasks: tuple[Task, ...]


NODE = Stack(
    check='npm test',
    check_output='Test Suites: 9 passed, 9 total\nTests: 42 passed, 42 total',
    tasks=(
        Task(prompt='Add a discount field to the cart total.', path='src/cart.ts'),
        Task(prompt='Show the shipping estimate on the order page.', path='src/order.ts'),
        Task(prompt='Trim whitespace from the search query.', path='src/search.ts'),
        Task(prompt='Return 404 for a product that was removed.', path='src/product.ts'),
        Task(prompt='Sort the reviews by date.', path='src/reviews.ts'),
    ),
)
PYTHON = Stack(
    check='uv run pytest',
    check_output='58 passed in 4.12s',
    tasks=(
        Task(prompt='Round the tax to two decimals.', path='src/tax.py'),
        Task(prompt='Add a due date to the invoice.', path='src/invoice.py'),
        Task(prompt='Log the customer id when a charge fails.', path='src/charge.py'),
        Task(prompt='Accept refunds without a reason.', path='src/refund.py'),
    ),
)
TERRAFORM = Stack(
    check='terraform validate',
    check_output='Success! The configuration is valid.',
    tasks=(
        Task(prompt='Give the bucket a lifecycle rule.', path='modules/storage/main.tf'),
        Task(prompt='Raise the database backup window.', path='modules/database/main.tf'),
        Task(prompt='Tag every resource with its owner.', path='main.tf'),
    ),
)


def read_file(path: str) -> Call:
    return Call(tool='Read', given={'file_path': path}, result='1\tfile contents')


def edit_file(path: str) -> Call:
    given = {'file_path': path, 'old_string': 'before', 'new_string': 'after'}
    return Call(tool='Edit', given=given, result=f'The file {path} has been updated.')


def run_command(command: str, output: str, *, seconds: int = 8) -> Call:
    return Call(tool='Bash', given={'command': command}, result=output, seconds=seconds)


def fail_command(command: str, output: str, *, seconds: int = 8) -> Call:
    return Call(
        tool='Bash',
        given={'command': command},
        result=f'Exit code 1\n{output}',
        seconds=seconds,
        is_error=True,
    )


def deny_edit(path: str, reason: str, *, kind: str) -> Call:
    given = {'file_path': path, 'old_string': 'before', 'new_string': 'after'}
    return Call(tool='Edit', given=given, result=reason, seconds=1, is_error=True, denial=kind)


def build_task_turn(stack: Stack, folder: str, index: int) -> Turn:
    task = stack.tasks[index % len(stack.tasks)]
    path = f'{folder}/{task.path}'
    check = run_command(stack.check, stack.check_output, seconds=20 + index % 7)
    return Turn(
        prompt=task.prompt,
        calls=(read_file(path), edit_file(path), check),
        reply=f'Done. I changed {task.path} and the checks pass.',
    )


def build_task_turns(stack: Stack, folder: str, first: int) -> tuple[Turn, ...]:
    return tuple(build_task_turn(stack, folder, first + offset) for offset in range(3))
