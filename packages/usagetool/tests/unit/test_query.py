from dataclasses import dataclass, fields
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.errors import InvalidQueryError
from rygentic_usagetool.query import FILE_REFUSAL, run_query
from rygentic_usagetool.store import UsageTables, create_tables

from packages.usagetool.tests.records import build_batch

if TYPE_CHECKING:
    from pathlib import Path

TABLE_NAMES = tuple(table.name for table in fields(UsageTables))
MARKER = 'zzsecretmarker'


def rejected_statement_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'sql',
        [
            pytest.param('select * from nothing', id='unknown-table'),
            pytest.param('select nothing from calls', id='unknown-column'),
            pytest.param('select cast(tool as int) from calls', id='failed-cast'),
            pytest.param('selec 1', id='syntax'),
            pytest.param('select 1; select 2', id='two-statements'),
        ],
    )


def file_read_cases() -> pytest.MarkDecorator:
    statements = {
        'csv': "select * from read_csv('missing.csv')",
        'parquet': "select * from read_parquet('missing.parquet')",
        'ipc': "select * from read_ipc('missing.arrow')",
        'json': "select * from read_json('missing.json')",
        'ndjson': "select * from read_ndjson('missing.ndjson')",
        'upper-case': "select * from READ_CSV ('missing.csv')",
        'quoted': """select * from "read_csv"('missing.csv')""",
        'back-quoted': "select * from `read_csv`('missing.csv')",
        'block-comment': "select * from read_csv/* /* nested */ */('missing.csv')",
        'line-comment': "select * from read_csv-- note\n('missing.csv')",
    }
    return pytest.mark.parametrize(
        'sql', [pytest.param(sql, id=name) for name, sql in statements.items()]
    )


@pytest.fixture
def filled_tables() -> UsageTables:
    return create_tables((build_batch(),))


@dataclass(slots=True, kw_only=True, frozen=True)
class MarkedFiles:
    directory: Path

    def write(self, name: str) -> str:
        path = self.directory.joinpath(name)
        path.write_text(f'{MARKER}\n{MARKER}\n', encoding='utf-8')
        if path.suffix in ('.jsonl', '.ndjson'):
            path.write_text(f'{{"{MARKER}":"{MARKER}"}}\n', encoding='utf-8')

        return path.as_posix()

    def find_missing(self, name: str) -> str:
        return self.directory.joinpath('missing', name).as_posix()


@pytest.fixture
def marked_files(tmp_path: Path) -> MarkedFiles:
    return MarkedFiles(directory=tmp_path)


def file_name_cases() -> pytest.MarkDecorator:
    names = ('e.csv', 'e.CSV', 'e.jsonl', 'e.ndjson', 'e.parquet', 'e.ipc', 'e.arrow', 'e.feather')
    return pytest.mark.parametrize('name', [pytest.param(name, id=name) for name in names])


def statement_form_cases() -> pytest.MarkDecorator:
    forms = {
        'select': "select * from '{path}'",
        'unknown-column': "select nope from '{path}'",
        'join': "select * from calls join '{path}' using (tool)",
        'comma-join': "select * from calls, '{path}'",
        'subquery': "select * from sessions where title in (select * from '{path}')",
        'exists': "select * from calls where exists (select * from '{path}')",
        'common-table': "with x as (select * from '{path}') select * from x",
        'unused-common-table': "with x as (select * from '{path}') select 1",
        'union': "select tool from calls union all select * from '{path}'",
        'explain': "explain select * from '{path}'",
        'create-table': "create table z as select * from '{path}'",
        'parentheses': "select * from (('{path}'))",
        'escape-string': "select * from E'{path}'",
        'named-like-the-copy': """with "e__hidden_dot__csv" as (select 1) select * from '{path}'""",
    }
    return pytest.mark.parametrize(
        'statement', [pytest.param(form, id=name) for name, form in forms.items()]
    )


def escaped_dot_cases() -> pytest.MarkDecorator:
    escapes = {'hex': '\\x2E', 'octal': '\\056', 'unicode': '\\' + 'u002e', 'plain': '\\.'}
    return pytest.mark.parametrize(
        'escape', [pytest.param(escape, id=name) for name, escape in escapes.items()]
    )


def unquoted_name_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'sql',
        [
            pytest.param('select * from e.csv', id='bare'),
            pytest.param('select * from "e.csv"', id='double-quoted'),
            pytest.param('select * from `e.csv`', id='back-quoted'),
        ],
    )


def file_value_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'sql',
        [
            pytest.param("select * from calls where file_path = 'package.json'", id='equals'),
            pytest.param("select * from calls where file_path like '%.csv'", id='like'),
            pytest.param("select * from calls where file_path in ('a.json', 'b.csv')", id='in'),
            pytest.param(
                "select * from calls where calls.file_path = 'e.parquet'", id='qualified-column'
            ),
            pytest.param("select * from calls where file_path = 'src/read_csv.py'", id='reader'),
        ],
    )


class TestRunQuery:
    def test_each_table_is_named_by_its_field(self, filled_tables: UsageTables) -> None:
        rows = run_query(filled_tables, 'show tables')

        assert rows['name'].sort().to_list() == sorted(TABLE_NAMES)

    @given(limit=st.integers(min_value=0, max_value=20))
    def test_at_most_limit_rows_are_returned(self, limit: int) -> None:
        tables = create_tables(map(build_batch, map(str, range(10))))

        assert run_query(tables, 'select * from calls', limit=limit).height == min(limit, 10)

    @rejected_statement_cases()
    def test_a_statement_polars_rejects_is_refused(
        self, filled_tables: UsageTables, sql: str
    ) -> None:
        with pytest.raises(InvalidQueryError) as refusal:
            run_query(filled_tables, sql)

        assert refusal.value.reason

    @file_read_cases()
    def test_a_function_that_reads_a_file_is_refused(
        self, filled_tables: UsageTables, sql: str
    ) -> None:
        with pytest.raises(InvalidQueryError, match='reading files is not allowed'):
            run_query(filled_tables, sql)


class TestFileTables:
    def find_refusal(self, tables: UsageTables, sql: str) -> str:
        with pytest.raises(InvalidQueryError) as refusal:
            run_query(tables, sql)

        assert MARKER not in str(refusal.value)
        return refusal.value.reason

    def assert_file_refused(
        self, tables: UsageTables, statement: str, *, existing: str, missing: str
    ) -> None:
        refusals = [
            self.find_refusal(tables, statement.format(path=path)) for path in (existing, missing)
        ]

        assert refusals == [FILE_REFUSAL, FILE_REFUSAL]

    @statement_form_cases()
    def test_a_file_named_as_a_table_is_refused_in_every_statement(
        self, filled_tables: UsageTables, marked_files: MarkedFiles, statement: str
    ) -> None:
        self.assert_file_refused(
            filled_tables,
            statement,
            existing=marked_files.write('e.csv'),
            missing=marked_files.find_missing('e.csv'),
        )

    @file_name_cases()
    def test_every_kind_of_file_polars_reads_is_refused(
        self, filled_tables: UsageTables, marked_files: MarkedFiles, name: str
    ) -> None:
        self.assert_file_refused(
            filled_tables,
            "explain select * from '{path}'",
            existing=marked_files.write(name),
            missing=marked_files.find_missing(name),
        )

    @escaped_dot_cases()
    def test_an_escaped_extension_is_refused(
        self, filled_tables: UsageTables, marked_files: MarkedFiles, escape: str
    ) -> None:
        path = marked_files.write('e.csv').replace('.csv', f'{escape}csv')

        assert self.find_refusal(filled_tables, f"from E'{path}' select *") == FILE_REFUSAL

    @unquoted_name_cases()
    def test_a_file_name_that_is_not_a_string_is_refused(
        self, filled_tables: UsageTables, sql: str
    ) -> None:
        assert self.find_refusal(filled_tables, sql) == FILE_REFUSAL

    @file_value_cases()
    def test_a_file_name_is_still_a_value(self, filled_tables: UsageTables, sql: str) -> None:
        assert run_query(filled_tables, sql).height == 0

    def test_an_error_beside_a_file_value_keeps_the_message_of_polars(
        self, filled_tables: UsageTables
    ) -> None:
        reason = self.find_refusal(
            filled_tables, "select nope from calls where file_path = 'a.csv'"
        )

        assert 'nope' in reason
        assert "'a.csv'" in reason
