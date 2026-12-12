from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.domain.values import Skill
from rygentic_skilltool.tune.errors import RewriteMismatchError, StaleSkillError
from rygentic_skilltool.tune.library.policy import (
    SKILL_NAME_CHARACTERS,
    Rewrite,
    RewritePolicy,
    SkillNamePolicy,
)

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

JIRA = Skill(name='jira', path='/jira/SKILL.md', description='Old.')


class TestSkillNamePolicy:
    valid_names = st.from_regex(r'[a-z0-9][a-z0-9-]{0,30}', fullmatch=True)
    other_text = st.text().filter(lambda name: not set(name) <= SKILL_NAME_CHARACTERS)

    @given(name=valid_names)
    def test_lowercase_hyphenated_names_are_valid(self, name: str) -> None:
        assert SkillNamePolicy(name=name).get_name_problem() is None

    @given(name=other_text | st.just('') | valid_names.map('-{}'.format))
    def test_other_names_are_refused(self, name: str) -> None:
        assert SkillNamePolicy(name=name).get_name_problem() is not None


@dataclass(slots=True, kw_only=True, frozen=True)
class RefusedRewrite:
    name: str
    rewrite: Rewrite
    problem_type: type[Exception]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def refused_rewrite_cases() -> pytest.MarkDecorator:
    stale = Rewrite(
        skill=JIRA,
        description='New.',
        before={'description': 'Edited by hand.'},
        after={'description': 'New.'},
    )
    lost_text = Rewrite(
        skill=JIRA,
        description='New.',
        before={'description': 'Old.'},
        after={'description': 'New'},
    )
    lost_key = Rewrite(
        skill=JIRA,
        description='New.',
        before={'description': 'Old.', 'license': 'MIT'},
        after={'description': 'New.'},
    )
    cases = (
        RefusedRewrite(name='stale', rewrite=stale, problem_type=StaleSkillError),
        RefusedRewrite(name='lost-text', rewrite=lost_text, problem_type=RewriteMismatchError),
        RefusedRewrite(name='lost-key', rewrite=lost_key, problem_type=RewriteMismatchError),
    )
    return pytest.mark.parametrize('refused', [case.param for case in cases])


class TestRewritePolicy:
    @refused_rewrite_cases()
    def test_a_rewrite_that_loses_something_is_refused(self, refused: RefusedRewrite) -> None:
        problem = RewritePolicy(rewrite=refused.rewrite).get_rewrite_problem()

        assert type(problem) is refused.problem_type

    @given(description=st.text(), others=st.dictionaries(st.text(), st.integers()))
    def test_changing_only_the_description_has_no_problem(
        self, description: str, others: dict[str, object]
    ) -> None:
        rewrite = Rewrite(
            skill=JIRA,
            description=description,
            before={**others, 'description': 'Old.\n'},
            after={**others, 'description': description},
        )

        assert RewritePolicy(rewrite=rewrite).get_rewrite_problem() is None
