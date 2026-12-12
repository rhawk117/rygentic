from collections import Counter
from operator import attrgetter
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.domain.values import LoopOptions, Split
from rygentic_skilltool.tune.errors import MalformedTriggerSetError, TruncatedRequestError
from rygentic_skilltool.tune.triggers.repository import (
    StratifiedSplitter,
    TriggerEntry,
    get_text_problem,
)

TRIGGERS_FILE = Path('triggers.yaml')


def truncated_text_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('- request: give PR #214 a review\n  skills: []\n', id='hash-in-request'),
            pytest.param('- request: plain request  # a note\n  skills: []\n', id='comment'),
        ],
    )


def whole_text_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'text',
        [
            pytest.param('- request: "give PR #214 a review"\n  skills: []\n', id='quoted'),
            pytest.param('- request: plain\n  skills: []  # a note\n', id='comment-elsewhere'),
            pytest.param('[{"request": "json #1", "skills": []}]', id='json'),
        ],
    )


class TestStratifiedSplitter:
    entries = st.lists(
        st.builds(
            TriggerEntry,
            request=st.text(min_size=1, max_size=20),
            skills=st.lists(st.sampled_from('abc'), max_size=2, unique=True).map(tuple),
        ),
        min_size=1,
        max_size=40,
        unique_by=attrgetter('request'),
    )
    options = st.builds(
        LoopOptions,
        validation_fraction=st.floats(min_value=0.05, max_value=0.95),
        seed=st.integers(min_value=0, max_value=1000),
    )

    @given(entries=entries, options=options)
    def test_every_request_appears_once_and_in_order(
        self, entries: list[TriggerEntry], options: LoopOptions
    ) -> None:
        examples = StratifiedSplitter(options=options).assign(entries)

        assert [example.request for example in examples] == [entry.request for entry in entries]
        assert len({example.request_id for example in examples}) == len(entries)

    @given(entries=entries, options=options, data=st.data())
    def test_the_split_does_not_depend_on_the_order(
        self, entries: list[TriggerEntry], options: LoopOptions, data: st.DataObject
    ) -> None:
        splitter = StratifiedSplitter(options=options)
        shuffled = data.draw(st.permutations(entries))

        splits, shuffled_splits = (
            {example.request: example.split for example in splitter.assign(order)}
            for order in (entries, shuffled)
        )

        assert splits == shuffled_splits

    @given(entries=entries, options=options)
    def test_every_large_enough_stratum_reaches_validation(
        self, entries: list[TriggerEntry], options: LoopOptions
    ) -> None:
        sizes = Counter(entry.stratum for entry in entries)
        large = {name for name, size in sizes.items() if size * options.validation_fraction >= 1}

        examples = StratifiedSplitter(options=options).assign(entries)

        assert large <= {
            tuple(sorted(example.expected))
            for example in examples
            if example.split is Split.VALIDATION
        }


class TestTextProblem:
    @truncated_text_cases()
    def test_a_request_yaml_cuts_at_a_comment_is_refused(self, text: str) -> None:
        assert isinstance(get_text_problem(TRIGGERS_FILE, text), TruncatedRequestError)

    @whole_text_cases()
    def test_a_request_yaml_reads_whole_has_no_problem(self, text: str) -> None:
        assert get_text_problem(TRIGGERS_FILE, text) is None

    def test_broken_yaml_is_malformed(self) -> None:
        problem = get_text_problem(TRIGGERS_FILE, '- request: [unclosed\n')

        assert isinstance(problem, MalformedTriggerSetError)
