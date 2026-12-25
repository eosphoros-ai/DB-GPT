"""Check the v0.8.3 wiki, knowledge source and model provider MySQL schemas."""

import re
from pathlib import Path

import pytest
from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects import mysql

from dbgpt_serve.model.models.models import ModelProviderConfigEntity
from dbgpt_serve.rag.knowledge_source.models import (
    KnowledgeSourceEntity,
    KnowledgeSourceKeyEntity,
    KnowledgeSourceSyncLogEntity,
)
from dbgpt_serve.rag.models.wiki_db import (
    KnowledgeWikiPageEntity,
    KnowledgeWikiPageRevisionEntity,
    KnowledgeWikiTaskEntity,
)

ROOT = Path(__file__).parents[6]
SCHEMA_PATHS = (
    "assets/schema/dbgpt.sql",
    "assets/schema/upgrade/v0_8_3/v0.8.3.sql",
    "assets/schema/upgrade/v0_8_3/upgrade_to_v0.8.3.sql",
)
ENTITIES = (
    ModelProviderConfigEntity,
    KnowledgeWikiPageEntity,
    KnowledgeWikiPageRevisionEntity,
    KnowledgeWikiTaskEntity,
    KnowledgeSourceEntity,
    KnowledgeSourceKeyEntity,
    KnowledgeSourceSyncLogEntity,
)


def _table_sql(sql: str, table_name: str) -> tuple[str, str]:
    match = re.search(
        rf"CREATE TABLE IF NOT EXISTS `{table_name}` \((.*?)\n\) ([^;]+);", sql, re.S
    )
    assert match, f"{table_name} is not created"
    databases = re.findall(
        r"^\s*USE\s+`?(\w+)`?\s*;", sql[: match.start()], re.I | re.M
    )
    assert databases and databases[-1].lower() == "dbgpt"
    return match[1], match[2]


@pytest.mark.parametrize("schema_path", SCHEMA_PATHS)
@pytest.mark.parametrize("entity", ENTITIES, ids=lambda e: e.__tablename__)
def test_mysql_schema_creates_table(schema_path, entity):
    sql = (ROOT / schema_path).read_text(encoding="utf-8")
    table = entity.__table__
    table_sql, options = _table_sql(sql, table.name)
    assert {
        "ENGINE=InnoDB",
        "AUTO_INCREMENT=1",
        "CHARSET=utf8mb4",
        "COLLATE=utf8mb4_unicode_ci",
    } <= set(options.split())

    columns = {
        name: definition.partition(" COMMENT ")[0].rstrip(",")
        for name, definition in re.findall(r"^\s*`(\w+)` (.+)$", table_sql, re.M)
    }
    assert list(columns) == list(table.columns.keys())
    dialect = mysql.dialect()
    for column in table.columns:
        definition = columns[column.name]
        mysql_type = column.type.compile(dialect=dialect).lower()
        if mysql_type == "integer":
            mysql_type = "int"
        assert re.match(rf"{re.escape(mysql_type)}(?:\s|$)", definition, re.I), (
            column.name
        )
        assert ("NOT NULL" in definition) == (not column.nullable), column.name
        if column.default is not None and column.default.is_scalar:
            assert definition.endswith(f"DEFAULT {column.default.arg!r}"), column.name

    assert "AUTO_INCREMENT" in columns["id"]
    assert "PRIMARY KEY (`id`)" in table_sql
    for index in table.indexes:
        index_columns = ",".join(f"`{column.name}`" for column in index.columns)
        assert f"KEY `{index.name}` ({index_columns})" in table_sql
    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint):
            names = ",".join(f"`{column.name}`" for column in constraint.columns)
            assert f"UNIQUE KEY `{constraint.name}` ({names})" in table_sql

    if entity is ModelProviderConfigEntity:
        # The existing model persistence table maintains these timestamps in MySQL.
        assert columns["gmt_created"] == "datetime DEFAULT CURRENT_TIMESTAMP"
        assert columns["gmt_modified"] == (
            "datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        )
