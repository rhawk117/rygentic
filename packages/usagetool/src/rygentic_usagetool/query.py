"""One SQL statement over the saved tables, with no way to read a file."""

import re
from contextlib import contextmanager
from dataclasses import fields
from typing import TYPE_CHECKING

import polars as pl

from rygentic_usagetool.errors import InvalidQueryError

if TYPE_CHECKING:
    from collections.abc import Generator

    from rygentic_usagetool.store import UsageTables

FILE_READER_CALL = re.compile(
    r'\bread_(?:csv|parquet|ipc|json|ndjson)\b["`]?\s*(?:\(|/\*|--)', re.IGNORECASE
)
ESCAPE_STRING = re.compile(r"(?<![\w'])e'", re.IGNORECASE)
FILE_EXTENSION = re.compile(
    r'\.(?=(?:csv|tsv|json|jsonl|ndjson|parquet|pq|ipc|arrow|feather)\b)', re.IGNORECASE
)
HIDDEN_DOT = '__hidden_dot__'
MISSING_FILE_TABLE = re.compile(rf"relation '[^\n]*{HIDDEN_DOT}[^\n]*' was not found")
FILE_REFUSAL = 'reading files is not allowed, query the saved tables only'
QUERY_LIMIT = 200


def is_file_access(sql: str) -> bool:
    if FILE_READER_CALL.search(sql) or HIDDEN_DOT in sql.lower():
        return True

    return '\\' in sql and ESCAPE_STRING.search(sql) is not None


@contextmanager
def translate_polars_errors() -> Generator[None]:
    try:
        yield
    except (Exception, pl.exceptions.PanicException) as error:
        message = str(error)
        if MISSING_FILE_TABLE.search(message):
            raise InvalidQueryError(reason=FILE_REFUSAL) from error

        raise InvalidQueryError(reason=message.replace(HIDDEN_DOT, '.')) from error


def run_query(tables: UsageTables, sql: str, *, limit: int = QUERY_LIMIT) -> pl.DataFrame:
    if is_file_access(sql):
        raise InvalidQueryError(reason=FILE_REFUSAL)

    frames = {table.name: getattr(tables, table.name).lazy() for table in fields(tables)}
    with translate_polars_errors():
        copy = FILE_EXTENSION.sub(HIDDEN_DOT, sql)
        pl.SQLContext(frames=frames).execute(copy, eager=False).collect_schema()

    with translate_polars_errors():
        statement = pl.SQLContext(frames=frames).execute(sql, eager=False)
        return statement.limit(limit).collect()
