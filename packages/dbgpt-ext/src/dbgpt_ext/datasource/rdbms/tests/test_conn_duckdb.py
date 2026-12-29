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


def test_query_ex_timeout_that_expires_before_the_query_starts(db, monkeypatch):
    # DuckDB clears an interrupt that arrives while the connection is idle, so the
    # query itself can complete. It must still be reported as timed out.
    class ImmediateTimer:
        def __init__(self, interval, function):
            self.function = function

        def start(self):
            self.function()

        def cancel(self):
            pass

    monkeypatch.setattr("dbgpt.datasource.rdbms.base.Timer", ImmediateTimer)
    with pytest.raises(TimeoutError):
        db.query_ex("SELECT 42", timeout=5)


def test_query_ex_late_timer_callback_does_not_interrupt_the_next_query(
    db, monkeypatch
):
    # Timer.cancel() does not stop a callback that has already started, so keep the
    # first query's callback and run it while the next query is executing.
    callbacks = []

    class ManualTimer:
        def __init__(self, interval, function):
            callbacks.append(function)

        def start(self):
            pass

        def cancel(self):
            pass

    monkeypatch.setattr("dbgpt.datasource.rdbms.base.Timer", ManualTimer)
    assert db.query_ex("SELECT 42", timeout=5) == (["42"], [(42,)])
    first_callback = callbacks[0]
    calls = []

    def run_first_callback(value: int) -> int:
        if not calls:
            calls.append(value)
            first_callback()
        return value

    with db.session_scope() as session:
        connection = session.connection().connection.driver_connection
        connection.create_function("run_first_callback", run_first_callback)

    # Large enough that DuckDB still has work left when the callback runs.
    sql = "SELECT count(run_first_callback(range::INTEGER)) AS n FROM range(100000)"
    assert db.query_ex(sql, timeout=5) == (["n"], [(100000,)])
    assert calls
