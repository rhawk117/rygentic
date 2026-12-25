import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from rygentic_prosetool.compare import compare_documents
from rygentic_prosetool.documents import Document
from rygentic_prosetool.rules.catalog import DEFAULT_RULES
from rygentic_prosetool.scan import ScanOptions, scan_document

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

PATTERN_HEADING = re.compile(r'(?m)^## (P\d\d)\. .*$')
EXAMPLE = re.compile(r'(?m)^(Before|After)[^\n]*:\n\n((?:>[^\n]*\n)+)')
INDEX_ROW = re.compile(r'(?m)^\| (P\d\d) \|.*\| ([^|]+) \|$')
CODE = re.compile(r'`([^`]+)`')


@dataclass(slots=True, kw_only=True, frozen=True)
class Example:
    rule_id: str
    before: str
    after: str


@dataclass(slots=True, kw_only=True, frozen=True)
class PatternSection:
    rule_id: str
    body: str

    @property
    def examples(self) -> Iterator[Example]:
        before = ''
        for kind, quote in EXAMPLE.findall(self.body):
            text = re.sub(r'(?m)^> ?', '', quote)
            if kind == 'Before':
                before = text
                continue

            yield Example(rule_id=self.rule_id, before=before, after=text)

    def list_phrases(self, label: str) -> list[tuple[str, str]]:
        lines = re.findall(rf'(?m)^{label}: (.*)$', self.body)
        return [(self.rule_id, phrase) for line in lines for phrase in CODE.findall(line)]


@dataclass(slots=True, kw_only=True, frozen=True)
class HumanizerSkill:
    root: Path

    @property
    def index(self) -> dict[str, str]:
        text = self.root.joinpath('SKILL.md').read_text('utf-8')
        return dict(INDEX_ROW.findall(text))

    @property
    def sections(self) -> list[PatternSection]:
        texts = [path.read_text('utf-8') for path in self.root.joinpath('references').glob('*.md')]
        return [*self.split_sections(text) for text in texts]

    @property
    def examples(self) -> list[Example]:
        return [*section.examples for section in self.sections]

    def split_sections(self, text: str) -> Iterator[PatternSection]:
        _, *parts = PATTERN_HEADING.split(text)
        headed = zip(parts[::2], parts[1::2], strict=True)
        return (PatternSection(rule_id=rule_id, body=body) for rule_id, body in headed)


@pytest.fixture
def skill(repository_root: Path) -> HumanizerSkill:
    root = repository_root.joinpath('plugins', 'cookbook', 'skills', 'humanizer')
    return HumanizerSkill(root=root)


class TestHumanizerSkill:
    rules = frozendict({rule.rule_id: rule for rule in DEFAULT_RULES})

    def list_matching(self, text: str) -> set[str]:
        document = Document(source='example.md', text=text)
        return set(scan_document(document, ScanOptions()).rule_counts)

    def matches(self, rule_id: str, phrase: str) -> bool:
        return bool(self.rules[rule_id].pattern.search(phrase))

    def test_the_index_and_the_references_list_the_same_patterns(
        self, skill: HumanizerSkill
    ) -> None:
        described = [section.rule_id for section in skill.sections]

        assert sorted(described) == sorted(skill.index)
        assert self.rules.keys() <= skill.index.keys()

    def test_the_index_says_which_patterns_have_a_rule(self, skill: HumanizerSkill) -> None:
        advisory = {rule.rule_id for rule in DEFAULT_RULES if rule.advisory}

        assert {key for key, value in skill.index.items() if value != 'no'} == self.rules.keys()
        assert {key for key, value in skill.index.items() if value == 'advisory'} == advisory

    def test_every_before_example_matches_its_own_rule(self, skill: HumanizerSkill) -> None:
        checked = [example for example in skill.examples if example.rule_id in self.rules]

        missed = [
            example.rule_id
            for example in checked
            if example.rule_id not in self.list_matching(example.before)
        ]
        assert missed == []

    @pytest.mark.regression
    def test_no_after_example_matches_a_rule_or_adds_a_fact(self, skill: HumanizerSkill) -> None:
        added = {
            example.rule_id: compare_documents(
                Document(source='before', text=example.before),
                Document(source='after', text=example.after),
            ).added
            for example in skill.examples
        }

        assert {rule_id: facts for rule_id, facts in added.items() if facts} == {}
        assert [*self.list_matching(example.after) for example in skill.examples] == []

    @pytest.mark.regression
    def test_the_listed_phrases_say_what_the_script_matches(self, skill: HumanizerSkill) -> None:
        matched = [*section.list_phrases('Script matches') for section in skill.sections]
        unmatched = [*section.list_phrases('Read for') for section in skill.sections]

        assert matched
        assert unmatched
        assert [entry for entry in matched if not self.matches(*entry)] == []
        assert [entry for entry in unmatched if self.matches(*entry)] == []
