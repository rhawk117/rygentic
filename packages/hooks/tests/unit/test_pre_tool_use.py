from hypothesis import given
from hypothesis import strategies as st
from rygentic_hooks.pre_tool_use import SuppressionPolicy, TextChange

plain_lines = st.lists(st.sampled_from(('x = 1', 'import os', '', 'print(x)  # note', '# typed')))
suppressed_lines = st.lists(
    st.sampled_from((
        'x = 1  # noqa',
        'import os  # NOQA: F401',
        '# ruff: noqa',
        'y = f()  # type: ignore',
        'z = g()  # ty: ignore[invalid-argument-type]',
    ))
)


def find_added(before: list[str], after: list[str]) -> tuple[str, ...]:
    change = TextChange(before='\n'.join(before), after='\n'.join(after))
    return SuppressionPolicy(change=change).added_suppressions


@given(plain=plain_lines, suppressed=suppressed_lines)
def test_every_added_suppression_is_listed(plain: list[str], suppressed: list[str]) -> None:
    assert sorted(find_added(plain, [*plain, *suppressed])) == sorted(suppressed)


@given(kept=suppressed_lines, plain=plain_lines)
def test_moving_suppressions_adds_none(kept: list[str], plain: list[str]) -> None:
    assert not find_added([*plain, *kept], [*kept, *plain])


@given(kept=suppressed_lines, removed=suppressed_lines)
def test_removing_suppressions_adds_none(kept: list[str], removed: list[str]) -> None:
    assert not find_added([*kept, *removed], kept)


@given(lines=suppressed_lines)
def test_reindenting_suppressions_adds_none(lines: list[str]) -> None:
    assert not find_added(lines, [f'    {line}' for line in lines])
