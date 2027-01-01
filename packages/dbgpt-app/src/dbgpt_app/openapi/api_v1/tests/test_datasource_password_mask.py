"""The legacy database list must never serialize the stored password."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from dbgpt_app.openapi.api_v1 import api_v1


def test_db_connect_list_masks_only_nonempty_passwords(monkeypatch):
    rows = [
        {"db_name": "sales", "db_user": "reader", "db_pwd": "original"},
        {"db_name": "local", "db_pwd": ""},
        {"db_name": "inventory", "db_pwd": None},
        {"db_name": "auth", "db_pwd": "hidden"},
    ]
    manager = Mock()
    manager.get_db_list.return_value = rows
    monkeypatch.setattr(api_v1, "CFG", SimpleNamespace(local_db_manager=manager))
    result = asyncio.run(api_v1.db_connect_list(None, SimpleNamespace(user_id="user")))
    manager.get_db_list.assert_called_once_with(db_name=None, user_id="user")
    assert result.data == [
        {"db_name": "sales", "db_user": "reader", "db_pwd": "******"},
        {"db_name": "local", "db_pwd": ""},
        {"db_name": "inventory", "db_pwd": None},
    ]
    assert rows[0]["db_pwd"] == "original"
