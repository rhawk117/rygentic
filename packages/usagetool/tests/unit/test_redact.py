from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.redact import MASK, redact_text

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

BODY = 'Zq7' * 14
PHRASE = 'hunter' + '2-correct'


@dataclass(slots=True, kw_only=True, frozen=True)
class SecretCase:
    name: str
    text: str
    expected: str

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name)


def build_around(name: str, secret: str, before: str = 'use ', after: str = ' now') -> SecretCase:
    return SecretCase(name=name, text=f'{before}{secret}{after}', expected=f'{before}{MASK}{after}')


def build_private_key(label: str) -> str:
    edge = '-' * 5
    return f'{edge}BEGIN {label}{edge}\n{BODY}\n{BODY}\n{edge}END {label}{edge}'


def key_format_cases() -> pytest.MarkDecorator:
    web_token = '.'.join(('ey' + 'J' + BODY, BODY, BODY))
    cases = [
        build_around('anthropic', 'sk-' + 'ant-api03-' + BODY),
        build_around('openai', 'sk-' + 'proj-' + BODY),
        build_around('github', 'gh' + 'p_' + BODY),
        build_around('github-fine', 'github' + '_pat_' + BODY),
        build_around('slack', 'xo' + 'xb-' + BODY),
        build_around('aws', 'AK' + 'IA' + 'Q7' * 8),
        build_around('google', 'AI' + 'za' + BODY),
        build_around('web-token', web_token),
        build_around('bearer', BODY, 'Authorization: Bearer ', '"'),
        build_around('url-password', PHRASE, 'postgres://admin:', '@db/app'),
        build_around('private-key', build_private_key('RSA PRIVATE ' + 'KEY'), 'key:\n', ''),
    ]
    return pytest.mark.parametrize('case', [case.param for case in cases])


def named_value_cases() -> pytest.MarkDecorator:
    cases = [
        build_around('shell', PHRASE, 'export DB_PASSWORD=', ' && run'),
        build_around('shell-quoted', 'two words', 'API_KEY="', '" run'),
        build_around('shell-single', 'two words', "client_secret='", "' run"),
        build_around('shell-joined', 'ab;cd', 'TOKEN=', '; echo'),
        build_around('flag', PHRASE, 'login --password ', ' --user bob'),
        build_around('flag-equals', PHRASE, 'login --token=', ' -v'),
        build_around('query', PHRASE, '/cb?access_token=', '&page=2'),
        build_around('json', PHRASE, '{"apiKey": "', '", "user": "bob"}'),
        build_around('json-number', '123456', '{"token": ', ', "user": "bob"}'),
        build_around('json-escaped', PHRASE, '{\\"password\\": \\"', '\\"}'),
        build_around('yaml', 'correct horse battery', 'password: ', '\nuser: bob'),
        build_around('yaml-quoted', PHRASE, "api-key: '", "'\nuser: bob"),
        build_around('yaml-block', 'line one\n  line two', 'secret: |\n  ', '\nuser: bob'),
        build_around('spoken', PHRASE, 'api key: ', ''),
    ]
    return pytest.mark.parametrize('case', [case.param for case in cases])


def authorization_cases() -> pytest.MarkDecorator:
    basic = 'dXNl' + 'cjpodW50ZXIy'
    digest = 'username="bob", ' + 'response="6629fae4"'
    cases = [
        build_around('basic', basic, 'Authorization: Basic ', ''),
        build_around('digest', digest, 'Authorization: Digest ', '\nHost: example.com'),
        build_around('token', PHRASE, 'curl -H "Authorization: Token ', '" /api'),
        build_around('proxy', basic, 'Proxy-Authorization: Basic ', ''),
        build_around('json', basic, '{"Authorization": "Basic ', '"}'),
        build_around('dict', PHRASE, "{'authorization': 'ApiKey ", "'}"),
        build_around('assigned', basic, 'headers["Authorization"] = "Basic ', '"'),
    ]
    return pytest.mark.parametrize('case', [case.param for case in cases])


def added_name_cases() -> pytest.MarkDecorator:
    cases = [
        build_around('passphrase', PHRASE, 'GPG_PASSPHRASE=', ' gpg'),
        build_around('private-key', PHRASE, '{"private_key": "', '"}'),
        build_around('access-key', PHRASE, 'aws_secret_access_key = ', ''),
        build_around('access-key-id', PHRASE, 'accessKeyId: ', ''),
        build_around('cookie', 'sid=abc123; Path=/', 'Set-Cookie: ', ''),
        build_around('dotted-setting', PHRASE, 'app.secret.key: ', ''),
    ]
    return pytest.mark.parametrize('case', [case.param for case in cases])


def mixed_line_cases() -> pytest.MarkDecorator:
    cases = [
        build_around('after-file-name', PHRASE, 'secrets.tf:9:  password = "', '"'),
        build_around('after-count', PHRASE, 'input_tokens: 5, password: ', ''),
        build_around('after-test-id', PHRASE, 'TestToken::test_x token=', ''),
    ]
    return pytest.mark.parametrize('case', [case.param for case in cases])


def list_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        ('before', 'between', 'after'),
        [
            pytest.param('{"tokens": ["', '", "', '"]}', id='json'),
            pytest.param('{\n  "secrets": [\n    "', '",\n    "', '"\n  ]\n}', id='lines'),
            pytest.param('{\\"tokens\\": [\\"', '\\", \\"', '\\"]}', id='escaped'),
            pytest.param("'cookies': ['", "', '", "']", id='single-quoted'),
            pytest.param('tokens = ["', '", "', '"]', id='assigned'),
        ],
    )


def evidence_cases() -> pytest.MarkDecorator:
    texts = {
        'count': 'input_tokens: 5',
        'count-json': '{"max_tokens": 4096, "model": "opus"}',
        'count-camel': 'outputTokens: 12,',
        'counts-assigned': 'input_tokens=5 output_tokens=7',
        'count-flag': 'run --max-tokens 8000 now',
        'count-list': '{"input_tokens": [1, 2]}',
        'grep-python': 'test_token_verifier.py:12: def check(): pass',
        'grep-rust': 'src/tokenize.rs:4: fn main() {}',
        'grep-terraform': 'secrets.tf:9: resource "a" "b" {',
        'test-id': 'tests/a.py::TestParseAccessTokenClaims::test_x PASSED',
        'basic-prose': 'the basic authentication setup is documented',
        'authorization-prose': 'authorization: role based access',
    }
    return pytest.mark.parametrize('text', [pytest.param(texts[name], id=name) for name in texts])


class TestRedactText:
    @key_format_cases()
    def test_a_known_format_is_masked(self, case: SecretCase) -> None:
        redaction = redact_text(case.text)

        assert (redaction.text, redaction.masked) == (case.expected, 1)

    @named_value_cases()
    def test_the_value_of_a_secret_name_is_masked(self, case: SecretCase) -> None:
        redaction = redact_text(case.text)

        assert (redaction.text, redaction.masked) == (case.expected, 1)

    @authorization_cases()
    def test_an_authorization_credential_is_masked(self, case: SecretCase) -> None:
        redaction = redact_text(case.text)

        assert (redaction.text, redaction.masked) == (case.expected, 1)

    @added_name_cases()
    def test_more_names_are_secret(self, case: SecretCase) -> None:
        redaction = redact_text(case.text)

        assert (redaction.text, redaction.masked) == (case.expected, 1)


class TestRedactWholeText:
    fragments = st.sampled_from((
        'sk-' + 'ant-' + BODY,
        'gh' + 'p_' + BODY,
        'AK' + 'IA' + 'Q7' * 8,
        '.'.join(('ey' + 'J' + BODY, BODY, BODY)),
        build_private_key('PRIVATE ' + 'KEY'),
        '-----BEGIN ',
        'PRIVATE KEY-----',
        'password',
        'token',
        '--secret ',
        'Bearer ',
        '://u:',
        '@host',
        BODY,
        MASK,
        '=',
        ':',
        ' ',
        '\n',
        '"',
        "'",
        '\\',
        '|',
        ';',
        '{',
        '}',
        '[',
        ']',
        ', ',
        '1',
        'tokens',
        '.py',
        'Authorization',
        'Basic ',
        'Digest ',
        'cookie',
    ))
    texts = st.lists(fragments | st.text(max_size=3), max_size=14).map(''.join)

    @mixed_line_cases()
    def test_the_rest_of_a_kept_line_is_still_masked(self, case: SecretCase) -> None:
        redaction = redact_text(case.text)

        assert (redaction.text, redaction.masked) == (case.expected, 1)

    @list_cases()
    def test_each_item_of_a_secret_list_is_masked(
        self, before: str, between: str, after: str
    ) -> None:
        redaction = redact_text(f'{before}{PHRASE}{between}{BODY}{after}')

        expected = f'{before}{MASK}{between}{MASK}{after}'
        assert (redaction.text, redaction.masked) == (expected, 2)

    @evidence_cases()
    def test_evidence_is_kept(self, text: str) -> None:
        redaction = redact_text(text)

        assert (redaction.text, redaction.masked) == (text, 0)

    def test_each_value_is_counted(self) -> None:
        redaction = redact_text(f'TOKEN={PHRASE}\nSECRET={PHRASE}')

        assert (redaction.text, redaction.masked) == (f'TOKEN={MASK}\nSECRET={MASK}', 2)

    def test_an_unfinished_private_key_is_masked_to_the_end(self) -> None:
        key = build_private_key('PRIVATE ' + 'KEY')

        assert redact_text(f'cut {key[:60]}').text == f'cut {MASK}'

    @pytest.mark.parametrize(
        'text',
        [
            pytest.param('git commit -m "fix the parser"', id='command'),
            pytest.param('https://example.com:8080/path', id='port'),
            pytest.param('a task-runner-with-a-rather-long-name here', id='hyphens'),
            pytest.param('password = ""', id='empty-value'),
        ],
    )
    def test_plain_text_is_left_alone(self, text: str) -> None:
        redaction = redact_text(text)

        assert (redaction.text, redaction.masked) == (text, 0)

    @given(text=texts)
    def test_masking_twice_changes_nothing(self, text: str) -> None:
        once = redact_text(text)

        twice = redact_text(once.text)

        assert (twice.text, twice.masked) == (once.text, 0)

    @pytest.mark.parametrize(
        'unit',
        [
            'a',
            'token',
            'token=',
            'token: a ',
            'password="',
            "secret='\\",
            '--token ',
            'eyJ-',
            'eyJa.',
            'sk-',
            '://a:',
            '@',
            'Bearer ',
            '-----BEGIN ',
            'token: |\n',
            ' ',
            '\\',
            ';',
            'tokens: [1, ',
            'tokens": [',
            'token = ["',
            'input_tokens: 1, ',
            'a_token.py:',
            'token::',
            'Authorization: ',
            'Authorization: Digest ',
            'private key ',
            'token=a\'token=""',
            'token: [masked] ',
        ],
    )
    def test_a_long_line_is_read_in_linear_time(self, unit: str) -> None:
        text = unit * (100_000 // len(unit))

        once = redact_text(text)

        assert redact_text(once.text).masked == 0
