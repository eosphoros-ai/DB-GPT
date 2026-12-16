"""Regression coverage for the v1 datasource listing response."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from dbgpt_app.openapi.api_v1 import api_v1
from dbgpt_serve.datasource.manages.db_conn_info import DBConfig
from dbgpt_serve.utils.auth import UserRequest


def test_db_connect_list_omits_passwords(monkeypatch):
    visible_rows = [
        {"db_name": "sales", "db_user": "reader", "db_type": "mysql"},
        {"db_name": "inventory", "db_user": "", "db_type": "sqlite"},
    ]
    rows = [
        {**visible_rows[0], "db_pwd": "test-password"},
        {**visible_rows[1], "db_pwd": None},
        {"db_name": "auth", "db_pwd": "test-password"},
    ]
    manager = Mock()
    manager.get_db_list.return_value = rows
    monkeypatch.setattr(api_v1, "CFG", SimpleNamespace(local_db_manager=manager))

    response = asyncio.run(
        api_v1.db_connect_list(db_name=None, user_info=UserRequest(user_id="001"))
    )

    assert response.success
    assert response.data == visible_rows
    assert all("db_pwd" in row for row in rows)
    manager.get_db_list.assert_called_once_with(db_name=None, user_id="001")


def _edit_manager(monkeypatch):
    manager = Mock()
    manager.storage.get_db_config.return_value = {
        "db_name": "sales",
        "db_pwd": "stored-password",
    }
    manager.edit_db.return_value = True
    monkeypatch.setattr(api_v1, "CFG", SimpleNamespace(local_db_manager=manager))
    return manager


def test_db_connect_edit_keeps_stored_password_when_blank(monkeypatch):
    manager = _edit_manager(monkeypatch)
    config = DBConfig(db_type="mysql", db_name="sales", db_user="reader")

    response = asyncio.run(
        api_v1.db_connect_edit(db_config=config, user_token=UserRequest())
    )

    assert response.success
    manager.storage.get_db_config.assert_called_once_with("sales")
    assert manager.edit_db.call_args.args[0].db_pwd == "stored-password"


def test_db_connect_edit_writes_a_new_password(monkeypatch):
    manager = _edit_manager(monkeypatch)
    config = DBConfig(
        db_type="mysql", db_name="sales", db_user="reader", db_pwd="new-password"
    )

    response = asyncio.run(
        api_v1.db_connect_edit(db_config=config, user_token=UserRequest())
    )

    assert response.success
    manager.storage.get_db_config.assert_not_called()
    assert manager.edit_db.call_args.args[0].db_pwd == "new-password"
