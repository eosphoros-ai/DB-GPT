"""Read-only SQL boundary for the model-facing SQL tools."""

import json
import sqlite3

import pytest

from dbgpt_app.openapi.api_v1.tools.chart_query import make_chart_query
from dbgpt_app.openapi.api_v1.tools.sql_read_only import (
    ReadOnlySqlError,
    read_only_sql,
)
from dbgpt_ext.datasource.rdbms.conn_sqlite import SQLiteConnector

CTE_WRITE = "WITH chosen AS (SELECT 1)\nDELETE FROM accounts\nRETURNING id;"


@pytest.mark.parametrize(
    "sql",
    [
        CTE_WRITE,
        "WITH chosen AS (SELECT 1) UPDATE accounts SET balance = 0",
        "WITH chosen AS (SELECT 1) INSERT INTO accounts(id, balance) SELECT 1, 0",
        "WITH removed AS (DELETE FROM accounts RETURNING id) SELECT * FROM removed",
        "WITH changed AS (UPDATE accounts SET balance = 0 RETURNING id) "
        "SELECT * FROM changed",
        "SELECT * INTO backup FROM accounts",
        "SELECT * FROM accounts INTO OUTFILE '/tmp/accounts.csv'",
        "SELECT 1; DELETE FROM accounts",
        "EXPLAIN DELETE FROM accounts",
        "DROP TABLE accounts",
        "",
    ],
)
def test_rejects_non_read_only_statements(sql):
    with pytest.raises(ReadOnlySqlError):
        read_only_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM accounts",
        "WITH chosen AS (SELECT 1) SELECT * FROM chosen",
        "WITH RECURSIVE chosen AS (SELECT 1) SELECT * FROM chosen",
        "EXPLAIN QUERY PLAN SELECT * FROM accounts",
        "select `id` from accounts;",
        "SELECT 'DELETE FROM accounts; INTO backup' AS description",
        'SELECT "delete", "into" FROM accounts -- DELETE FROM accounts',
    ],
)
def test_accepts_single_read_only_statement(sql):
    assert read_only_sql(sql)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "sql",
    [
        CTE_WRITE,
        "WITH chosen AS (SELECT 1) UPDATE accounts SET balance = 0 RETURNING id",
        "WITH chosen AS (SELECT 1) INSERT INTO accounts VALUES (3, 0) RETURNING id",
        "SELECT 1; DELETE FROM accounts",
    ],
)
async def test_chart_query_rejects_cte_write_without_touching_sqlite(tmp_path, sql):
    database_path = tmp_path / "accounts.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER)"
        )
        connection.executemany(
            "INSERT INTO accounts (id, balance) VALUES (?, ?)",
            [(1, 100), (2, 200)],
        )
        connection.commit()

    connector = SQLiteConnector.from_file_path(str(database_path))
    try:
        chart_query = make_chart_query({}, connector)
        payload = json.loads(await chart_query(sql=sql, display_type="response_table"))
    finally:
        connector.close()

    assert payload["success"] is False
    assert payload["error_code"] == "SQL_READ_ONLY_REQUIRED"

    with sqlite3.connect(database_path) as connection:
        remaining = connection.execute(
            "SELECT id, balance FROM accounts ORDER BY id"
        ).fetchall()
    assert remaining == [(1, 100), (2, 200)]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 'x' /*!50000 INTO OUTFILE '/tmp/p' */",
        "SELECT 1 /*!50000 ; DELETE FROM users */",
        "SELECT 1 /*! INTO DUMPFILE '/tmp/p' */",
        "SELECT 1 /*M!100100 INTO OUTFILE '/tmp/p' */",
        "SELECT query_to_xml('WITH d AS (DELETE FROM users RETURNING id) "
        "SELECT * FROM d', true, false, '')",
        "SELECT table_to_xml('users', true, false, '')",
        "SELECT database_to_xml(true, false, '')",
        "SELECT schema_to_xml('public', true, false, '')",
        "SELECT set_config('default_transaction_read_only', 'off', false)",
        "SELECT pg_catalog.set_config('role', 'postgres', false)",
        "SELECT U&\"set_\\0063onfig\"('role', 'postgres', false)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT 1, pg_read_file('/etc/passwd') AS x",
        "SELECT ('/etc/passwd'::text).pg_read_file",
        "SELECT ('/etc/passwd'::text).U&\"pg_read_\\0066ile\"",
        "SELECT ('/etc/passwd'::text).U&\"pg_read_!0066ile\" UESCAPE '!'",
        "SELECT pg_terminate_backend(1234)",
        "SELECT pg_create_logical_replication_slot('s', 'pgoutput')",
        "SELECT pg_start_backup('label')",
        "SELECT lo_import('/etc/passwd')",
        "SELECT LOAD_FILE('/etc/passwd')",
        "SELECT `LOAD_FILE`('/etc/passwd')",
        "SELECT * FROM read_text('/etc/passwd')",
        "SELECT * FROM glob('/etc/*')",
        "SELECT * FROM (VALUES (1)) AS a(x) LEFT JOIN glob('/etc/*') AS g ON TRUE",
        "SELECT ('server'::text).postgres_fdw_disconnect",
        "SELECT getenv('HOME')",
        "SELECT * FROM duckdb_secrets()",
        "SELECT * FROM file('/etc/passwd', 'LineAsString')",
        "SELECT load_extension('/tmp/evil.so')",
    ],
)
def test_rejects_executable_comments_and_side_effect_functions(sql):
    with pytest.raises(ReadOnlySqlError):
        read_only_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT '/*!50000 not executable inside string */' AS literal",
        "SELECT 1 /* ordinary block comment */ FROM accounts",
        "SELECT file, url, system, sleep FROM downloads WHERE file = 'a.csv'",
        "WITH file (id, url) AS (SELECT 1, 'https://example.com') "
        "SELECT id, url FROM file",
        "WITH c1 AS (SELECT 1), glob (id) AS (SELECT 2) SELECT id FROM glob",
        "SELECT * FROM (VALUES (1)) AS file(id)",
        "SELECT * FROM (VALUES (1)) file(id)",
        "SELECT * FROM accounts AS file(id, balance)",
        "SELECT * FROM accounts a LEFT JOIN accounts AS file(id) ON TRUE",
        "SELECT * FROM accounts a LEFT JOIN accounts file(id) ON TRUE",
        "SELECT * FROM ONLY accounts AS file(id)",
        "SELECT * FROM orders, accounts AS file(id)",
        "SELECT * FROM generate_series(1, 2) WITH ORDINALITY AS file(val, ord)",
        "SELECT 'abc' GLOB ('a*')",
        "SELECT 'abc' NOT GLOB ('b*')",
        "SELECT (q).file FROM (SELECT 1 AS file) AS q",
    ],
)
def test_accepts_benign_comments_and_column_or_cte_identifiers(sql):
    assert read_only_sql(sql)
