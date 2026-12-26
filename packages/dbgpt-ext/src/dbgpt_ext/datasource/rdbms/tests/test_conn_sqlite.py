"""
Run unit test with command: pytest dbgpt/datasource/rdbms/tests/test_conn_sqlite.py
"""

import os
import tempfile

import pytest
from sqlalchemy.dialects import mysql

from dbgpt_ext.datasource.rdbms.conn_sqlite import SQLiteConnector


@pytest.fixture
def db():
    temp_db_file = tempfile.NamedTemporaryFile(delete=False)
    temp_db_file.close()
    conn = SQLiteConnector.from_file_path(temp_db_file.name)
    yield conn
    try:
        # TODO: Failed on windows
        os.unlink(temp_db_file.name)
    except Exception as e:
        print(f"An error occurred: {e}")


def test_get_table_names(db):
    assert list(db.get_table_names()) == []


def test_get_table_info(db):
    assert db.get_table_info() == ""


def test_get_table_info_with_table(db):
    db.run("CREATE TABLE test (id INTEGER);")
    print(db._sync_tables_from_db())
    table_info = db.get_table_info()
    assert "CREATE TABLE test" in table_info


def test_run_sql(db):
    result = db.run("CREATE TABLE test(id INTEGER);")
    assert result[0] == ("id", "INTEGER", 0, None, 0)


def test_run_no_throw(db):
    assert db.run_no_throw("this is a error sql") == []


def test_get_indexes(db):
    db.run("CREATE TABLE test (name TEXT);")
    db.run("CREATE INDEX idx_name ON test(name);")
    indexes = db.get_indexes("test")
    assert indexes == [{"name": "idx_name", "column_names": ["name"]}]


def test_get_indexes_empty(db):
    db.run("CREATE TABLE test (id INTEGER PRIMARY KEY);")
    assert db.get_indexes("test") == []


def test_get_show_create_table(db):
    db.run("CREATE TABLE test (id INTEGER PRIMARY KEY);")
    assert (
        db.get_show_create_table("test") == "CREATE TABLE test (id INTEGER PRIMARY KEY)"
    )


def test_get_fields(db):
    db.run("CREATE TABLE test (id INTEGER PRIMARY KEY);")
    assert db.get_fields("test") == [("id", "INTEGER", 0, None, 1)]


def test_get_charset(db):
    assert db.get_charset() == "UTF-8"


def test_get_collation(db):
    assert db.get_collation() == "UTF-8"


def test_table_simple_info(db):
    db.run("CREATE TABLE test (id INTEGER PRIMARY KEY);")
    assert db.table_simple_info() == ["test(id);"]


def test_get_table_info_no_throw(db):
    db.run("CREATE TABLE test (id INTEGER PRIMARY KEY);")
    assert db.get_table_info_no_throw("xxxx_table").startswith("Error:")


def test_query_ex(db):
    db.run("CREATE TABLE test (id INTEGER PRIMARY KEY);")
    db.run("insert into test(id) values (1)")
    db.run("insert into test(id) values (2)")
    field_names, result = db.query_ex("select * from test")
    assert field_names == ["id"]
    assert result == [(1,), (2,)]

    field_names, result = db.query_ex("select * from test", fetch="one")
    assert field_names == ["id"]
    assert result == [1]


def test_colon_in_a_value_is_not_a_parameter(db):
    db.run("CREATE TABLE notes (body TEXT DEFAULT ':new');")
    db.run("INSERT INTO notes (body) VALUES (':urgent')")
    sql = "SELECT body FROM notes WHERE body LIKE '%:urgent%'"

    assert db.run(sql) == [("body",), (":urgent",)]
    assert db.query_ex(sql) == (["body"], [(":urgent",)])


@pytest.mark.parametrize("value", ['{"done":true}', "a::b", ":a:b", "12:30", ":"])
def test_colons_reach_the_database_unchanged(db, value):
    assert db.run(f"SELECT '{value}' AS v") == [("v",), (value,)]
    assert db.query_ex(f"SELECT '{value}' AS v") == (["v"], [(value,)])


def test_query_ex_keeps_parameters_and_colons_the_caller_escaped(db):
    sql = r"SELECT '\:urgent' AS label"

    assert db.query_ex(sql) == (["label"], [(":urgent",)])
    assert db.query_ex(f"{sql}, :day AS day", params={"day": 7}) == (
        ["label", "day"],
        [(":urgent", 7)],
    )


@pytest.mark.parametrize(
    "value",
    [
        "1",
        """'{"Done":true,"x":"f(1)"}'""",
        "'it''s late, go'",
        '"Now, please"',
        r"'a, b\'",
        r"'C:\'",
    ],
)
def test_convert_sql_write_to_select(db, value):
    select_sql = db.convert_sql_write_to_select(
        f"INSERT INTO notes (body, day) VALUES ({value}, '2')"
    )

    assert select_sql == f"SELECT * FROM notes WHERE body={value} AND day='2'"


@pytest.mark.parametrize("value", [r"'it\'s late, go'", "'a\\\nb), go'"])
def test_convert_sql_write_to_select_in_mysql(db, monkeypatch, value):
    # A backslash escapes a quote in MySQL, but not in SQLite
    monkeypatch.setattr(db._engine, "dialect", mysql.dialect())

    select_sql = db.convert_sql_write_to_select(
        f"INSERT INTO notes (body, day) VALUES ({value}, '2')"
    )

    assert select_sql == f"SELECT * FROM notes WHERE body={value} AND day='2'"


@pytest.mark.parametrize("comment", ["", " /* 'note)' */"])
def test_run_reads_back_a_value_ending_in_a_backslash(db, comment):
    db.run("CREATE TABLE notes (body TEXT, day TEXT);")

    result = db.run(rf"INSERT INTO notes (body, day) VALUES ('a, b\', 'c:\'){comment}")

    assert result == [("body", "day"), ("a, b\\", "c:\\")]


def test_run_reads_back_a_value_with_commas(db):
    db.run("CREATE TABLE notes (body TEXT);")
    body = '{"Done":true,"x":1}'

    result = db.run(f"INSERT INTO notes (body) VALUES ('{body}')")

    assert result == [("body",), (body,)]


def test_get_grants(db):
    assert db.get_grants() == []


def test_get_users(db):
    assert db.get_users() == []


def test_get_table_comments(db):
    assert db.get_table_comments() == []
    db.run("CREATE TABLE test (id INTEGER PRIMARY KEY);")
    assert db.get_table_comments() == [
        ("test", "CREATE TABLE test (id INTEGER PRIMARY KEY)")
    ]


def test_get_database_names(db):
    db.get_database_names() == []


def test_db_dir_exist_dir():
    with tempfile.TemporaryDirectory() as temp_dir:
        new_dir = os.path.join(temp_dir, "new_dir")
        file_path = os.path.join(new_dir, "sqlite.db")
        db = SQLiteConnector.from_file_path(file_path)
        assert os.path.exists(new_dir) is True
        assert list(db.get_table_names()) == []
    with tempfile.TemporaryDirectory() as existing_dir:
        file_path = os.path.join(existing_dir, "sqlite.db")
        db = SQLiteConnector.from_file_path(file_path)
        assert os.path.exists(existing_dir) is True
        assert list(db.get_table_names()) == []


def test_db_file_path_without_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    db = SQLiteConnector.from_file_path("relative.db")
    try:
        assert (tmp_path / "relative.db").is_file()
        assert list(db.get_table_names()) == []
    finally:
        db.close()


@pytest.mark.parametrize("table_name", ["Order Details", "order"])
def test_get_indexes_and_table_simple_info_quote_table_name(db, table_name):
    # Table names with spaces or SQL keywords must be quoted in PRAGMA calls
    db.run(f'CREATE TABLE "{table_name}" (id INTEGER, name TEXT);')
    db.run(f'CREATE INDEX "idx name" ON "{table_name}"(name);')
    assert db.get_indexes(table_name) == [
        {"name": "idx name", "column_names": ["name"]}
    ]
    assert db.table_simple_info() == [f"{table_name}(id,name);"]
