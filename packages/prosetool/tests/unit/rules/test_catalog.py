from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_prosetool.rule import match_phrases
from rygentic_prosetool.rules.catalog import DEFAULT_RULES

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet


@given(before=st.sampled_from(('', ' ', '(', '-')), after=st.sampled_from(('', ' ', '.', '!')))
def test_a_phrase_matches_in_any_case_between_words(before: str, after: str) -> None:
    pattern = match_phrases('key role', 'of course!')

    assert pattern.search(f'{before}Key ROLE{after}')
    assert pattern.search(f'{before}Of course!{after}')


@given(letter=st.characters(categories=('Ll', 'Lu', 'Nd')))
def test_a_phrase_inside_a_word_does_not_match(letter: str) -> None:
    pattern = match_phrases('key role')

    assert not pattern.search(f'{letter}key role')
    assert not pattern.search(f'key role{letter}')


@dataclass(slots=True, kw_only=True, frozen=True)
class Tell:
    rule_id: str
    line: str
    name: str = ''
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name or self.rule_id, marks=self.marks)


def tell_cases() -> pytest.MarkDecorator:
    curly = '\N{LEFT DOUBLE QUOTATION MARK}so\N{RIGHT DOUBLE QUOTATION MARK}'
    tells = [
        Tell(rule_id='P01', line='It is a testament to the team.'),
        Tell(rule_id='P02', line='A leading expert spoke.'),
        Tell(rule_id='P03', line='It grew, highlighting demand.'),
        Tell(rule_id='P04', line='A vibrant town.'),
        Tell(rule_id='P05', line='Studies show growth.'),
        Tell(rule_id='P06', line='Despite these challenges it grew.'),
        Tell(rule_id='P07', line='We delve deeper.'),
        Tell(rule_id='P08', line='It serves as a gate.'),
        Tell(rule_id='P09', line='It is not just a tool but a habit.'),
        Tell(rule_id='P10', line='It has speed, scale, and reach. It needs time, care, and money.'),
        Tell(rule_id='P12', line='It runs from dawn to dusk, from coast to coast.'),
        Tell(rule_id='P13', line='No setup needed.'),
        Tell(rule_id='P14', line='One thing \N{EM DASH} another.'),
        Tell(rule_id='P15', line='**A** and **B** and **C**'),
        Tell(rule_id='P16', line='- **Speed:** it is fast'),
        Tell(rule_id='P17', line='## Strategic Plans And Partnerships'),
        Tell(rule_id='P18', line='Done \N{ROCKET}'),
        Tell(rule_id='P19', line=f'They said {curly}.'),
        Tell(rule_id='P20', line='I hope this helps'),
        Tell(rule_id='P21', line='It is believed that it closed.'),
        Tell(rule_id='P22', line='Great question!'),
        Tell(rule_id='P23', line='In order to start'),
        Tell(rule_id='P24', line='It could potentially fail.'),
        Tell(rule_id='P25', line='The future looks bright.'),
        Tell(rule_id='P26', line='The report is high-quality.'),
        Tell(rule_id='P27', line='At its core it is a list.'),
        Tell(rule_id='P28', line="Let's dive in."),
        Tell(rule_id='P29', line='## Speed\n\nIt matters.\n\nPeople leave slow pages.'),
        Tell(rule_id='P30', line='It was added to replace a loop.'),
        Tell(rule_id='P31', line='It ran. It broke. It stopped.'),
        Tell(rule_id='P32', line='Symmetry is the language of trust.'),
        Tell(rule_id='P33', line='It broke. Look, it happens.'),
        Tell(rule_id='P34', line='As an AI language model I agree.'),
        Tell(rule_id='P35', line='Overall, it works.'),
        Tell(rule_id='P36', line='We leverage it.'),
    ]
    return pytest.mark.parametrize('tell', [tell.param for tell in tells])


def variant_cases() -> pytest.MarkDecorator:
    documented = (pytest.mark.regression,)
    variants = [
        Tell(rule_id='P07', line='They delved deeper.', name='past-tense'),
        Tell(rule_id='P07', line='The culinary landscape changed.', name='abstract-landscape'),
        Tell(rule_id='P08', line='It represents a change.', name='represents', marks=documented),
        Tell(rule_id='P09', line='It is fast, no wasted motion.', name='tail', marks=documented),
        Tell(rule_id='P09', line="This isn't a tool, it's a mindset.", name='contrast'),
        Tell(rule_id='P09', line="It's not a bug. It's a feature.", name='contrast-split'),
        Tell(rule_id='P09', line="It doesn't just run, it flies.", name='contrast-verb'),
        Tell(rule_id='P14', line='The policy--announced late.', name='unspaced-hyphens'),
        Tell(rule_id='P15', line='**A** is\n**B** and\n**C** too', name='bold-over-lines'),
        Tell(rule_id='P17', line='## Global Plans and New Partnerships', name='minor-word'),
        Tell(rule_id='P17', line='## 1. Global Plans and New Partnerships', name='numbered'),
        Tell(
            rule_id='P18',
            line='\N{REGIONAL INDICATOR SYMBOL LETTER U}\N{REGIONAL INDICATOR SYMBOL LETTER S}',
            name='flag',
        ),
        Tell(rule_id='P18', line='Due \N{ALARM CLOCK}', name='clock'),
        Tell(rule_id='P31', line='No setup. No config files.', name='paired-no'),
        Tell(rule_id='P32', line='It is not a tool but a mirror.', name='not-but'),
        Tell(rule_id='P34', line='Dear [Your Name], hello', name='placeholder'),
        Tell(rule_id='P34', line='Seen on 2025-XX-XX.', name='date-placeholder'),
        Tell(rule_id='P34', line='It grew :contentReference[1]', name='citation-markup'),
        Tell(rule_id='P34', line='It grew turn0search3', name='search-marker'),
        Tell(rule_id='P34', line='[x](https://a.example/?utm_source=openai)', name='tracking'),
        Tell(rule_id='P35', line='## Key Takeaways', name='closing-heading'),
    ]
    return pytest.mark.parametrize('tell', [variant.param for variant in variants])


def plain_line_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'line',
        [
            pytest.param('## Install the tool', id='sentence-case-heading'),
            pytest.param('- item one, two and three', id='plain-list-item'),
            pytest.param('Use **one** bold word.', id='one-bold-word'),
            pytest.param('Run it with --strict on.', id='command-option'),
            pytest.param('| a | b |', id='table-row'),
            pytest.param('It is not only slow.', id='negation-without-a-turn'),
            pytest.param('Print it in landscape mode.', id='page-orientation'),
            pytest.param('It is a high-quality report.', id='hyphenated-pair-before-its-noun'),
            pytest.param('## Working with the GitHub API', id='heading-with-a-product-name'),
            pytest.param('Open [your guide](guide.md) first.', id='link-that-says-your'),
            pytest.param('It has speed, scale, and reach.', id='one-triplet'),
            pytest.param('It runs from dawn to dusk.', id='one-range'),
            pytest.param('It ran. It broke.', id='two-short-sentences'),
            pytest.param('## Speed\n\nPages load in a second on most phones.', id='full-lead-in'),
        ],
    )


class TestDefaultRules:
    def list_matching(self, line: str) -> list[str]:
        return [rule.rule_id for rule in DEFAULT_RULES if rule.pattern.search(line)]

    @tell_cases()
    def test_a_tell_matches_its_own_rule_only(self, tell: Tell) -> None:
        assert self.list_matching(tell.line) == [tell.rule_id]

    @variant_cases()
    def test_a_variant_matches_the_same_rule(self, tell: Tell) -> None:
        assert self.list_matching(tell.line) == [tell.rule_id]

    @plain_line_cases()
    def test_a_plain_line_matches_no_rule(self, line: str) -> None:
        assert self.list_matching(line) == []

    def test_two_hyphens_count_as_a_dash(self) -> None:
        assert self.list_matching('One thing -- another.') == ['P14']

    def test_every_rule_has_its_own_id(self) -> None:
        assert len({rule.rule_id for rule in DEFAULT_RULES}) == len(DEFAULT_RULES)
