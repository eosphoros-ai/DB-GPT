"""
Run unit test with command: pytest dbgpt/datasource/rdbms/tests/test_conn_duckdb.py
"""

import tempfile

import pytest
from sqlalchemy import text

from dbgpt_ext.datasource.rdbms.conn_duckdb import DuckDbConnector


@pytest.fixture
def db():
    temp_db_file = tempfile.NamedTemporaryFile(delete=False)
    temp_db_file.close()
    conn = DuckDbConnector.from_file_path(temp_db_file.name + "duckdb.db")
    yield conn


def test_get_users(db):
    assert db.get_users() == []


def test_get_table_names(db):
    assert list(db.get_table_names()) == []


def test_get_charset(db):
    assert db.get_charset() == "UTF-8"


def test_get_table_comments(db):
    assert db.get_table_comments("test") == []


def test_table_simple_info(db):
    assert db.table_simple_info() == []


def test_execute(db):
    assert list(db.run("SELECT 42")[0]) == ["42"]


def test_run_reads_back_what_it_wrote(db):
    # run() does not commit a CREATE TABLE in DuckDB
    with db.session_scope() as session:
        session.execute(text("CREATE TABLE notes (body TEXT)"))

    result = db.run("INSERT INTO notes (body) VALUES (':urgent')")

    assert result == [("body",), (":urgent",)]


@pytest.mark.parametrize(
    "literal, body",
    [
        (r"E'it\'s late, :urgent'", "it's late, :urgent"),
        (r"E'it''s \', :urgent'", "it's ', :urgent"),
        ("E'a\\\nb), :urgent'", "a\nb), :urgent"),
    ],
)
def test_run_reads_back_an_escape_string(db, literal, body):
    with db.session_scope() as session:
        session.execute(text("CREATE TABLE notes (body TEXT, day TEXT)"))

    result = db.run(f"INSERT INTO notes (body, day) VALUES ({literal}, '2')")

    assert result == [("body", "day"), (body, "2")]


@pytest.mark.parametrize(
    "write_sql, expected_rows",
    [
        ("INSERT INTO users (id, name) VALUES (2, 2)", [(1, 1), (2, 2)]),
        ("UPDATE users SET name = 5 WHERE id = 1", [(1, 5)]),
        ("DELETE FROM users WHERE id = 1", []),
    ],
)
def test_run_write_does_not_send_mysql_use(db, write_sql, expected_rows):
    with db.session_scope() as session:
        session.execute(text("CREATE TABLE users (id INTEGER, name INTEGER)"))
        session.execute(text("INSERT INTO users (id, name) VALUES (1, 1)"))

    db.run(write_sql)

    assert db.run("SELECT id, name FROM users ORDER BY id")[1:] == expected_rows
