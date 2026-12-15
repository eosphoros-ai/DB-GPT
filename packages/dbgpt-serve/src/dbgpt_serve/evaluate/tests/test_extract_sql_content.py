"""Tests for pulling the SQL statement out of a benchmark model reply.

The reply is free text from an LLM. The extracted statement is executed and
its result is compared with the standard answer, so a wrong extraction turns
a correct answer into a wrong one.
"""

import sqlite3

import pytest

from ..service.benchmark.user_input_execute_service import UserInputExecuteService


@pytest.fixture
def service():
    # The extraction reads no service state. Running __init__ would create the
    # benchmark manager singleton and its directories.
    return UserInputExecuteService.__new__(UserInputExecuteService)


@pytest.mark.parametrize(
    "content, expected",
    [
        ("SELECT a FROM t", "SELECT a FROM t"),
        ("```sql\nSELECT a FROM t\n```", "SELECT a FROM t"),
        (
            "```sql\nWITH c AS (SELECT 1 AS x) SELECT x FROM c\n```",
            "WITH c AS (SELECT 1 AS x) SELECT x FROM c",
        ),
        ('[{"sql": "SELECT a FROM t"}]', "SELECT a FROM t"),
        (
            "WITH RECURSIVE r(n) AS (SELECT 1) SELECT n FROM r",
            "WITH RECURSIVE r(n) AS (SELECT 1) SELECT n FROM r",
        ),
        (
            "```sql\nWITH a AS MATERIALIZED (SELECT 1 AS x) SELECT x FROM a\n```",
            "WITH a AS MATERIALIZED (SELECT 1 AS x) SELECT x FROM a",
        ),
        (
            'WITH "big orders" AS (SELECT id FROM o) SELECT id FROM "big orders"',
            'WITH "big orders" AS (SELECT id FROM o) SELECT id FROM "big orders"',
        ),
    ],
)
def test_existing_formats_still_extract(service, content, expected):
    assert service._extract_sql_content(content) == expected


@pytest.mark.parametrize(
    "content, expected",
    [
        (
            "Here is the query for customers with more than 5 orders:\n"
            "```sql\nSELECT name FROM customers WHERE order_count > 5\n```",
            "SELECT name FROM customers WHERE order_count > 5",
        ),
        (
            "With this query you get the total:\n"
            "```sql\nSELECT SUM(amount) FROM orders\n```",
            "SELECT SUM(amount) FROM orders",
        ),
        (
            "```sql\nSELECT DISTINCT city FROM shops\n```\n"
            "This returns each city without duplicates.",
            "SELECT DISTINCT city FROM shops",
        ),
        (
            "I will select the largest city:\n"
            "```sql\nSELECT city FROM shops ORDER BY size DESC LIMIT 1\n```",
            "SELECT city FROM shops ORDER BY size DESC LIMIT 1",
        ),
        (
            "SELECT name FROM users WHERE note = 'deal with it'",
            "SELECT name FROM users WHERE note = 'deal with it'",
        ),
        (
            "Totals with a CTE:\n"
            "WITH t AS MATERIALIZED (SELECT 1 AS x) SELECT x FROM t",
            "WITH t AS MATERIALIZED (SELECT 1 AS x) SELECT x FROM t",
        ),
        (
            "Join orders with customers, then group:\n"
            "```sql\nWITH c AS (SELECT id FROM customers) "
            "SELECT COUNT(*) FROM orders JOIN c ON orders.cid = c.id\n```",
            "WITH c AS (SELECT id FROM customers) "
            "SELECT COUNT(*) FROM orders JOIN c ON orders.cid = c.id",
        ),
    ],
)
def test_prose_around_the_sql_is_ignored(service, content, expected):
    assert service._extract_sql_content(content) == expected


CTE = "WITH c AS (SELECT 1 AS x) SELECT x FROM c"


@pytest.mark.parametrize(
    "content, expected",
    [
        (f"```text\nselect the required columns\n```\n```sql\n{CTE}\n```", CTE),
        (f"```python\n# select the rows\n```\n```\n{CTE}\n```", CTE),
        (f"```Markdown\nselect the columns\n```\n{CTE}", CTE),
        (f"```json\n{{}}\n```\n```sqlite\n{CTE}\n```", CTE),
        # No SQL block: a statement inside another kind of code is still used.
        (
            'I will select it:\n```json\n[{"sql": "SELECT a FROM t"}]\n```',
            "SELECT a FROM t",
        ),
        ("I will select it: ```sql SELECT a FROM t```", "SELECT a FROM t"),
        (
            "```sql SELECT a\nFROM t WHERE a IN (SELECT b FROM u)```",
            "SELECT a\nFROM t WHERE a IN (SELECT b FROM u)",
        ),
        (
            "```sql\n-- select the rows with a value\nSELECT a FROM t\n```",
            "SELECT a FROM t",
        ),
        # A comment on the fence line, after the label or without one.
        ("```sql -- select the rows\nSELECT a FROM t;\n```", "SELECT a FROM t;"),
        ("```sql-- select the rows\nSELECT a FROM t;\n```", "SELECT a FROM t;"),
        ("```sql /* select it */\nSELECT a FROM t\n```", "SELECT a FROM t"),
        ("```-- select the rows\nSELECT a FROM t\n```", "SELECT a FROM t"),
        (f"```sql -- with a CTE\n{CTE}\n```", CTE),
        (f"```text select the columns```\n```sql\n{CTE}\n```", CTE),
    ],
)
def test_the_sql_block_is_used_before_other_blocks(service, content, expected):
    assert service._extract_sql_content(content) == expected


@pytest.mark.parametrize("prefix", ["", "Orders with a total:\n"])
@pytest.mark.parametrize(
    "sql",
    [
        "WITH /* source */ c AS (SELECT 1 AS x) SELECT x FROM c",
        "WITH/* a * b */c /* d */ AS /* e */ (SELECT 1 AS x) SELECT x FROM c",
        "WITH -- source\n c AS (SELECT 1 AS x) SELECT x FROM c",
        "WITH RECURSIVE /* n */ c(x) AS (SELECT 1) SELECT x FROM c",
        'WITH "a""b" AS (SELECT 1 AS x) SELECT x FROM "a""b"',
        "WITH `a``b` AS (SELECT 1 AS x) SELECT x FROM `a``b`",
        'WITH c("a)b") AS (SELECT 1) SELECT * FROM c',
        'WITH c(x, "a ""(b)""") AS (SELECT 1, 2) SELECT x FROM c',
        "WITH c(`a)b`, [c)d]) AS (SELECT 1, 2) SELECT `a)b` FROM c",
        "WITH c('a)b') AS (SELECT 1) SELECT * FROM c",
        'WITH c("") AS (SELECT 1) SELECT * FROM c',
        "WITH c(😀) AS (SELECT 1) SELECT * FROM c",
        'WITH c(x, 😀, "") AS (SELECT 1, 2, 3) SELECT x FROM c',
        "WITH c(/* a) */ x, -- b)\n y) AS (SELECT 1, 2) SELECT x FROM c",
    ],
)
def test_cte_with_comments_or_escaped_names_is_kept(service, sql, prefix):
    extracted = service._extract_sql_content(prefix + sql)
    assert extracted == sql
    assert sqlite3.connect(":memory:").execute(extracted).fetchall() == [(1,)]
