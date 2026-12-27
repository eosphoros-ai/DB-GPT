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


@pytest.mark.parametrize(
    "table_name",
    [
        "Order Details",
        "order",
        "sales-2026",
        'odd"name',
        "my.table",
        "a':b",
    ],
)
def test_table_simple_info_special_table_names(db, table_name):
    quoted = db._engine.dialect.identifier_preparer.quote_identifier(table_name)
    with db.session_scope() as session:
        session.connection().exec_driver_sql(
            f"CREATE TABLE {quoted} (id INTEGER, name VARCHAR);"
        )
    assert db.table_simple_info() == [f"{table_name}(id,name);"]


def test_table_simple_info_embedded_quote_and_schema_isolation(db):
    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql('CREATE TABLE "odd""name" (a INTEGER, b VARCHAR);')
        conn.exec_driver_sql("CREATE TABLE oddname (x INTEGER, y VARCHAR);")
        conn.exec_driver_sql("CREATE VIEW ignored_view AS SELECT 1 AS v;")
        conn.exec_driver_sql("CREATE SCHEMA other;")
        conn.exec_driver_sql('CREATE TABLE other."odd""name" (z DOUBLE);')
    assert db.table_simple_info() == ['odd"name(a,b);', "oddname(x,y);"]


def test_table_simple_info_collation_isolation(db):
    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql("CREATE TABLE staging (a INTEGER);")
        conn.exec_driver_sql('CREATE VIEW "stáging" AS SELECT 1 AS v;')
        conn.exec_driver_sql('CREATE SCHEMA "máin";')
        conn.exec_driver_sql('CREATE TABLE "máin".staging (m INTEGER);')
        conn.exec_driver_sql("SET default_collation = 'noaccent';")
    assert db.table_simple_info() == ["staging(a);"]

    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql('CREATE SCHEMA "Ä";')
        conn.exec_driver_sql('CREATE SCHEMA "ä";')
        conn.exec_driver_sql('CREATE TABLE "Ä".upper_t (u INTEGER);')
        conn.exec_driver_sql('CREATE TABLE "ä".lower_t (l INTEGER);')
        conn.exec_driver_sql("SET schema = 'ä';")
    assert db.table_simple_info() == ["lower_t(l);"]


def test_table_simple_info_temp_table_visibility_and_shadowing(db):
    with db.session_scope() as session:
        session.connection().exec_driver_sql("CREATE TEMP TABLE only_tmp (t INTEGER);")
    assert db.table_simple_info() == ["only_tmp(t);"]

    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql("CREATE TABLE perm (id INTEGER);")
        conn.exec_driver_sql('CREATE TABLE "Staging" (old_col INTEGER);')
        conn.exec_driver_sql("CREATE TEMP TABLE staging (tmp INTEGER);")
    assert db.table_simple_info() == ["perm(id);", "only_tmp(t);", "staging(tmp);"]


def test_table_simple_info_case_insensitive_schema_and_database(db, tmp_path):
    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql('CREATE SCHEMA "Analytics";')
        conn.exec_driver_sql('CREATE TABLE "Analytics".staging (a INTEGER);')
        conn.exec_driver_sql("CREATE TABLE main_only (m INTEGER);")
        conn.exec_driver_sql("SET schema = 'analytics';")
    assert db.table_simple_info() == ["staging(a);"]

    attached_path = str(tmp_path / "attached.duckdb").replace("'", "''")
    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql(f"ATTACH '{attached_path}' AS \"MixedCase\";")
        conn.exec_driver_sql('CREATE TABLE "MixedCase".main.events (e_id INTEGER);')
        conn.exec_driver_sql("USE mixedcase;")
    assert db.table_simple_info() == ["events(e_id);"]


def test_table_simple_info_configured_schema_case_insensitive(tmp_path):
    db_path = str(tmp_path / "schema_test.duckdb")
    conn = DuckDbConnector.from_file_path(db_path, schema="analytics")
    try:
        with conn.session_scope() as session:
            raw = session.connection()
            raw.exec_driver_sql('CREATE SCHEMA "Analytics";')
            raw.exec_driver_sql('CREATE TABLE "Analytics".staging (a INTEGER);')
            raw.exec_driver_sql("CREATE TABLE main_only (m INTEGER);")
            raw.exec_driver_sql("CREATE TEMP TABLE tmp_only (t INTEGER);")
        assert conn.table_simple_info() == ["staging(a);"]
    finally:
        conn.close()


def test_table_simple_info_preserves_column_order_under_default_order_desc(db):
    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql("CREATE TABLE staging (b INTEGER, a INTEGER, c INTEGER);")
        conn.exec_driver_sql("SET default_order = 'DESC';")
    assert db.table_simple_info() == ["staging(b,a,c);"]


def test_table_simple_info_search_path_precedence(db):
    with db.session_scope() as session:
        conn = session.connection()
        conn.exec_driver_sql('CREATE SCHEMA "S1";')
        conn.exec_driver_sql('CREATE SCHEMA "S2";')
        conn.exec_driver_sql('CREATE TABLE "S1".shared (from_s1 INTEGER);')
        conn.exec_driver_sql('CREATE TABLE "S2".shared (from_s2 INTEGER);')
        conn.exec_driver_sql('CREATE TABLE "S2".only_s2 (v INTEGER);')
        conn.exec_driver_sql("CREATE TEMP TABLE only_s2 (from_tmp INTEGER);")
        conn.exec_driver_sql("SET search_path = 's1,s2';")
    assert db.table_simple_info() == ["shared(from_s1);", "only_s2(from_tmp);"]
