"""Tests for pulling the SQL statement out of a benchmark model reply.

The reply is free text from an LLM. The extracted statement is executed and
its result is compared with the standard answer, so a wrong extraction turns
a correct answer into a wrong one.
"""

from unittest.mock import Mock

import pytest

from ..service.benchmark.models import FileParseTypeEnum
from ..service.benchmark.user_input_execute_service import UserInputExecuteService


@pytest.fixture
def service():
    return UserInputExecuteService(
        compare_service=Mock(), file_type=FileParseTypeEnum.GITHUB
    )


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
