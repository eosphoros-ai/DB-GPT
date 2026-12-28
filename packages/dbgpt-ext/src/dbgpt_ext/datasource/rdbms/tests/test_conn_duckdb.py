"""
Run unit test with command: pytest dbgpt/datasource/rdbms/tests/test_conn_duckdb.py
"""

import tempfile
import time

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


def test_query_ex_timeout_interrupts_long_query(db):
    # About 1e10 hash computations: minutes of work if it is not interrupted.
    slow_sql = (
        "SELECT sum(hash(a.range * b.range)) FROM range(100000) a, range(100000) b"
    )
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        db.query_ex(slow_sql, timeout=0.5)
    assert time.monotonic() - start < 10

    # The connector is still usable after the interrupted query.
    assert db.query_ex("SELECT 42", timeout=5) == (["42"], [(42,)])


def test_query_ex_timeout_that_expires_before_the_query_starts(db):
    # DuckDB clears an interrupt that arrives while the connection is idle, so the
    # query itself can complete. It must still be reported as timed out.
    with pytest.raises(TimeoutError):
        db.query_ex("SELECT 42", timeout=0)


def test_query_ex_timer_does_not_interrupt_the_next_query(db):
    # A finished query cancels its timer, so a later statement on the same
    # connection is not interrupted when the first deadline passes.
    assert db.query_ex("SELECT 42", timeout=0.2) == (["42"], [(42,)])
    time.sleep(0.3)
    assert db.query_ex("SELECT 42", timeout=5) == (["42"], [(42,)])
