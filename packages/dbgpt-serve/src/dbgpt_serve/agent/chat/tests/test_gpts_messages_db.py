"""Tests for GPT message storage and schema compatibility."""

from pathlib import Path

import pytest
from sqlalchemy import Column, MetaData, Table
from sqlalchemy.dialects import mysql, postgresql, sqlite

from dbgpt.storage.metadata import DatabaseManager
from dbgpt_serve.agent.db.gpts_messages_db import GptsMessagesDao, GptsMessagesEntity


def test_large_message_columns_use_longtext_on_mysql():
    for column_name in ("content", "action_report"):
        column_type = GptsMessagesEntity.__table__.c[column_name].type

        assert column_type.dialect_impl(mysql.dialect()).compile() == "LONGTEXT"


def test_large_message_columns_remain_portable_text():
    content_type = GptsMessagesEntity.__table__.c.content.type

    assert content_type.dialect_impl(sqlite.dialect()).compile() == "TEXT"
    assert content_type.dialect_impl(postgresql.dialect()).compile() == "TEXT"


@pytest.mark.parametrize("schema", ["dbgpt.sql", "upgrade/v0_8_3/v0.8.3.sql"])
def test_mysql_message_schema_includes_trace_id(schema):
    root = Path(__file__).parents[7]
    sql = (root / "assets/schema" / schema).read_text(encoding="utf-8")
    definition = sql.split("CREATE TABLE `gpts_messages` (", 1)[1].split(";", 1)[0]
    assert "`trace_id` varchar(64) DEFAULT NULL" in definition
    assert "KEY `ix_gpts_messages_trace_id` (`trace_id`)" in definition


@pytest.fixture
def legacy_messages(monkeypatch):
    # Each in-memory database needs a cold migration cache, even if Python
    # reuses a previous DatabaseManager's object id.
    monkeypatch.setattr("dbgpt.storage.metadata._base_dao._ensured_columns", set())
    db = DatabaseManager()
    db.init_db("sqlite:///:memory:")
    table = GptsMessagesEntity.__table__
    legacy = Table(
        table.name,
        MetaData(),
        *(
            Column(c.name, c.type, primary_key=c.primary_key, nullable=c.nullable)
            for c in table.columns
            if c.name != "trace_id"
        ),
    )
    legacy.create(db.engine)
    try:
        yield db, legacy
    finally:
        db.engine.dispose()


def test_agent_can_load_empty_history_before_first_append(legacy_messages):
    db, _ = legacy_messages
    dao = GptsMessagesDao(db)
    assert dao.get_by_agent("conv", "ToolCallingReAct") == []


@pytest.mark.parametrize(
    "read",
    [
        lambda dao: dao.get_by_agent("conv", "ToolCallingReAct")[0],
        lambda dao: dao.get_by_conv_id("conv")[0],
        lambda dao: dao.get_between_agents("conv", "user", "ToolCallingReAct")[0],
        lambda dao: dao.get_last_message("conv"),
    ],
    ids=["agent", "conversation", "between_agents", "last_message"],
)
def test_read_legacy_message_before_append(legacy_messages, read):
    db, legacy = legacy_messages
    message = {
        "conv_id": "conv",
        "sender": "user",
        "receiver": "ToolCallingReAct",
        "rounds": 1,
        "app_code": "chat",
        "app_name": "Chat Data",
        "content": "original",
    }
    with db.engine.begin() as conn:
        conn.execute(legacy.insert(), message)

    dao = GptsMessagesDao(db)
    old = read(dao)
    assert old.content == "original"
    assert old.trace_id is None

    new_id = dao.append({**message, "rounds": 2, "trace_id": "new-trace"})
    first, second = dao.get_by_conv_id("conv")
    assert (first.id, first.trace_id) == (old.id, None)
    assert (second.id, second.trace_id) == (new_id, "new-trace")
