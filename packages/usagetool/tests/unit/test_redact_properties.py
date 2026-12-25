import re
import string
from dataclasses import dataclass

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_usagetool.redact import MASK, Redaction, redact_text

ALNUM = string.ascii_letters + string.digits
EDGE = '-' * 5
PHRASE = 'hunter' + '2-correct'


def join_parts(*parts: str) -> str:
    return ''.join(parts)


@dataclass(slots=True, kw_only=True, frozen=True)
class Planted:
    before: str
    secret: str
    after: str

    @property
    def text(self) -> str:
        return f'{self.before}{self.secret}{self.after}'

    @property
    def masked_text(self) -> str:
        return f'{self.before}{MASK}{self.after}'


def plant(
    secrets: st.SearchStrategy[str], before: str = '', after: str = ''
) -> st.SearchStrategy[Planted]:
    return st.builds(Planted, before=st.just(before), secret=secrets, after=st.just(after))


def bodies(shortest: int) -> st.SearchStrategy[str]:
    return st.text(alphabet=ALNUM, min_size=shortest, max_size=shortest + 6)


def keys(shortest: int, *prefix: str) -> st.SearchStrategy[Planted]:
    return plant(bodies(shortest).map(join_parts(*prefix).__add__))


values = bodies(8)
numbers = st.integers(min_value=100_000, max_value=10**12).map(str)
keywords = st.sampled_from((
    'token',
    'secret',
    'password',
    'passwd',
    'passphrase',
    'cookie',
    'api_key',
    'apiKey',
    'private-key',
    'access.key',
    'ACCESS KEY'.replace(' ', ''),
))
names = st.builds(
    '{}{}{}'.format,
    st.sampled_from(('', 'DB_', 'my-')),
    keywords,
    st.sampled_from(('', '_value', '_ID')),
)
flags = names.map('--{}'.format)
dotted_names = st.builds('{}{}'.format, st.sampled_from(('', 'app.')), names)


def named(
    before: str, after: str = '', secrets: st.SearchStrategy[str] = values
) -> st.SearchStrategy[Planted]:
    return st.builds(
        Planted,
        before=dotted_names.map(before.format),
        secret=secrets,
        after=st.just(after),
    )


def flagged(before: str, after: str = '') -> st.SearchStrategy[Planted]:
    return st.builds(Planted, before=flags.map(before.format), secret=values, after=st.just(after))


web_tokens = st.builds(
    '{}{}.{}.{}'.format, st.just(join_parts('ey', 'J')), bodies(1), bodies(1), bodies(1)
)
private_keys = st.builds(
    '{0}BEGIN {1}{0}\n{2}\n{0}END {1}{0}'.format,
    st.just(EDGE),
    st.sampled_from(('PRIVATE ' + 'KEY', 'RSA PRIVATE ' + 'KEY', 'PGP PRIVATE ' + 'KEY BLOCK')),
    bodies(20),
)
blocks = st.builds('{}\n  {}'.format, values, values)
digests = values.map('username="bob", response="{}"'.format)

nested_frames = st.sampled_from((
    ('secret=" TOKEN="', '"'),
    ('secret="\nTOKEN="', '"'),
    (f'secret="{MASK} TOKEN="', '"'),
    ('login --secret " --token "', '"'),
    ('{"token": [secret": [\'', "']}"),
    ('token=a"secret=b" ', '"'),
    ('{"token": secret": ', '}'),
    (f'password: {MASK} token: ', ''),
    ('Authorization: Basic Authorization= Token ', ''),
    ('Bearer abcdefgh.bearer ', ''),
))

SUPPORTED_KINDS = (
    keys(8, 'sk-', 'ant-'),
    keys(20, 's', 'k-'),
    keys(16, 'gh', 'p_'),
    keys(16, 'gh', 's_'),
    keys(20, 'github', '_pat_'),
    keys(8, 'xo', 'xb-'),
    keys(8, 'xa', 'pp-'),
    keys(16, 'AK', 'IA'),
    keys(16, 'AS', 'IA'),
    keys(30, 'AI', 'za'),
    keys(16, 'GOC', 'SPX-'),
    keys(16, 'ya', '29.'),
    plant(web_tokens),
    plant(private_keys),
    plant(values, 'Bearer '),
    plant(values, 'postgres://admin:', '@db/app'),
    plant(values, 'Authorization: Basic '),
    plant(values, 'Proxy-Authorization: Token '),
    plant(digests, 'Authorization: Digest '),
    named('{}='),
    named('{}="', '"'),
    named("{} = '", "'"),
    named('{} := '),
    named('{} => "', '"'),
    named('{{"{}": "', '"}}'),
    named('{{"{}": ', '}}', numbers),
    named('{{\\"{}\\": \\"', '\\"}}'),
    named('{}: '),
    named('{}: |\n  ', secrets=blocks),
    named('{} = ["', '"]'),
    plant(values, '{"input_tokens": ["', '"]}'),
    named('{{"{}": [', ']}}', numbers),
    flagged('login {} '),
    flagged('login {} "', '"'),
)

plain_words = st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=6)
plain_lines = st.lists(plain_words, max_size=4).map(' '.join)

noise_fragments = st.sampled_from((
    'password="',
    "token='",
    'secret: |',
    'api_key=',
    '--secret ',
    'tokens: [',
    'Authorization: ',
    'Bearer ',
    '://user:',
    EDGE + 'BEGIN ',
    MASK,
    '"',
    "'",
    '\\',
    ':',
    '=',
    '@',
    ' ',
    '\n',
))
noise = st.lists(noise_fragments | st.text(max_size=3), max_size=6).map(''.join)
separators = st.sampled_from((' ', '\n'))

token_names = st.builds(
    '{}{}'.format,
    st.sampled_from(('', 'input_', 'max_', 'output', 'app.')),
    st.sampled_from(('tokens', 'Tokens', 'TOKENS')),
)
counts = st.sampled_from(('5', '4096', '1_000', '1,234', '12k', '3M', '+7', '-1', '0.5'))
count_forms = st.sampled_from((
    '{}: {}',
    '{}={}',
    '{} := {}',
    '{} => {}',
    '{{"{}": {}}}',
    '{{"{}": "{}"}}',
    '{}: {}, model',
    'run --{} {} now',
    '{{"{}": [{}, {}]}}',
))
EXTENSIONS = (
    'c h r cc cs ex go js kt md py rb rs sh tf ts cfg cjs clj cpp css erl exs hcl hpp ini '
    'jsx lua mdx mjs php ps1 pyi rst sql tsx txt vue xml yml zsh bash dart html java json '
    'scss toml yaml jsonc jsonl proto scala swift gradle svelte tfvars'
)
file_extensions = st.sampled_from(re.findall(r'\w+', EXTENSIONS))
file_stems = st.sampled_from(('secrets', 'test_token', 'src/password', 'app.cookie'))


class TestPlantedSecrets:
    every_kind = st.tuples(*SUPPORTED_KINDS).flatmap(st.permutations)
    any_kind = st.one_of(*SUPPORTED_KINDS)

    @given(planted=every_kind, filler=plain_lines)
    @example(
        planted=[Planted(before='password: ', secret=f'token="\n{PHRASE}', after='"')],
        filler='',
    ).via('two spans that touch are one secret')
    def test_each_secret_is_replaced_and_counted(self, planted: list[Planted], filler: str) -> None:
        text = f'\n{filler}\n'.join(item.text for item in planted)

        redaction = redact_text(text)

        expected = f'\n{filler}\n'.join(item.masked_text for item in planted)
        assert redaction == Redaction(text=expected, masked=len(planted))

    @pytest.mark.regression
    @given(planted=any_kind, head=noise, tail=noise, gap=separators)
    @example(
        planted=Planted(before="token = '", secret=PHRASE, after="'"),
        head="token='",
        tail='',
        gap=' ',
    ).via('an open quote earlier in the text hid the value')
    @example(
        planted=Planted(before='TOKEN="', secret=PHRASE, after='"'),
        head='secret="',
        tail='',
        gap=' ',
    ).via('a quoted value swallowed the next name and its opening quote')
    def test_a_secret_is_gone_from_any_text(
        self, planted: Planted, head: str, tail: str, gap: str
    ) -> None:
        redaction = redact_text(f'{head}{gap}{planted.text}{gap}{tail}')

        assert planted.secret not in redaction.text
        assert redaction.masked >= 1

    @pytest.mark.regression
    @given(frame=nested_frames, secret=values)
    @example(frame=('token=a"secret=b" ', '"'), secret=PHRASE).via(
        'a shell word swallowed the next name'
    )
    @example(frame=(f'password: {MASK} token: ', ''), secret=PHRASE).via(
        'a masked value hid the rest of its line'
    )
    def test_a_name_inside_an_earlier_value_is_found(
        self, frame: tuple[str, str], secret: str
    ) -> None:
        before, after = frame

        redaction = redact_text(f'{before}{secret}{after}')

        assert secret not in redaction.text
        assert redact_text(redaction.text).masked == 0

    @given(planted=any_kind, head=noise, tail=noise)
    def test_masking_a_masked_text_changes_nothing(
        self, planted: Planted, head: str, tail: str
    ) -> None:
        once = redact_text(f'{head}{planted.text}{tail}')

        twice = redact_text(once.text)

        assert twice == Redaction(text=once.text, masked=0)


class TestTextWithoutASecret:
    prose = st.text(alphabet=st.characters(exclude_characters=':=-_.', exclude_categories=('Cs',)))

    def assert_unchanged(self, text: str) -> None:
        redaction = redact_text(text)

        assert redaction == Redaction(text=text, masked=0)

    @given(text=prose)
    def test_prose_comes_back(self, text: str) -> None:
        self.assert_unchanged(text)

    @given(name=token_names, form=count_forms, count=counts)
    def test_a_number_under_a_tokens_name_stays(self, name: str, form: str, count: str) -> None:
        self.assert_unchanged(form.format(name, count, count))

    @given(stem=file_stems, extension=file_extensions, line=plain_lines)
    def test_a_file_name_before_a_colon_is_not_a_secret_name(
        self, stem: str, extension: str, line: str
    ) -> None:
        self.assert_unchanged(f'{stem}.{extension}:9: {line}')

    @given(name=names, member=plain_words, quote=st.sampled_from(('', '"', "'", ']')))
    def test_a_name_before_a_double_colon_is_not_a_secret_name(
        self, name: str, member: str, quote: str
    ) -> None:
        self.assert_unchanged(f'tests/{name}{quote}::{member} PASSED')
