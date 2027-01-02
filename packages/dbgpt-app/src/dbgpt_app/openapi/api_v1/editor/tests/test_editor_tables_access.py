from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dbgpt_app.openapi.api_v1.editor import api_editor_v1
from dbgpt_app.openapi.api_v1.editor.sql_editor import DataNode


@pytest.fixture
def editor(monkeypatch):
    records = {
        name: SimpleNamespace(user_id=owner)
        for name, owner in [
            ("sales", "alice"),
            ("personal", "001"),
            ("shared", ""),
            ("legacy", None),
        ]
    }
    manager = Mock()
    manager.storage.get_by_names.side_effect = records.get
    connector = manager.get_connector.return_value
    connector.get_table_names.return_value = ["orders"]
    connector.get_fields.return_value = [("quantity", "INTEGER", 1, "NO", "Units")]
    monkeypatch.setattr(api_editor_v1, "CFG", SimpleNamespace(local_db_manager=manager))

    app = FastAPI()
    app.include_router(api_editor_v1.router)
    with TestClient(app) as client:
        yield client, manager


def get_tables(client, db_name, user_id):
    response = client.get(
        "/v1/editor/db/tables",
        params={"db_name": db_name, "page_index": 1, "page_size": 20},
        headers={"user-id": user_id} if user_id else {},
    )
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    "db_name,user_id", [("sales", "bob"), ("sales", None), ("missing", "alice")]
)
def test_inaccessible_tables_do_not_open_connector(editor, db_name, user_id):
    client, manager = editor
    result = get_tables(client, db_name, user_id)
    assert result["success"] is False
    assert result["data"] is None
    manager.get_connector.assert_not_called()


@pytest.mark.parametrize(
    "db_name,user_id",
    [("sales", "alice"), ("personal", None), ("shared", "bob"), ("legacy", "bob")],
)
def test_accessible_tables_return_schema(editor, db_name, user_id):
    client, manager = editor
    result = get_tables(client, db_name, user_id)
    assert result["success"] is True
    field = DataNode(
        title="quantity",
        key="quantity",
        type="INTEGER",
        default_value=1,
        can_null="NO",
        comment="Units",
    )
    table = DataNode(title="orders", key="orders", type="table", children=[field])
    expected = DataNode(title=db_name, key=db_name, type="db", children=[table])
    assert result["data"] == expected.model_dump()
    manager.get_connector.assert_called_once_with(db_name)
