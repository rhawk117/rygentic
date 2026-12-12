from hypothesis import given
from hypothesis import strategies as st
from rygentic_hooks.stop import ProjectCheck, ReminderOptions, render_reminder

EXPECTED = """\
<project_reminder>
Before reporting back to the user, verify your work if you haven't already.
<commands>
- **Tests**: `uv run pytest`
</commands>
</project_reminder>"""


def test_reminder_lists_commands_as_markdown_inside_xml() -> None:
    check = ProjectCheck(name='Tests', command='uv run pytest')
    assert render_reminder(ReminderOptions(checks=(check,))) == EXPECTED


@given(checks=st.lists(st.builds(ProjectCheck)).map(tuple))
def test_reminder_lists_every_check_in_order(checks: tuple[ProjectCheck, ...]) -> None:
    reminder = render_reminder(ReminderOptions(checks=checks))
    listed = '\n'.join(check.listing for check in checks)
    assert listed in reminder
