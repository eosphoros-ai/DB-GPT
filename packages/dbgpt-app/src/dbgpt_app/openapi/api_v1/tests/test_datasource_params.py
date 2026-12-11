from types import SimpleNamespace

import pytest

from dbgpt_app.openapi.api_v1 import api_v1
from dbgpt_serve.utils.auth import UserRequest


@pytest.fixture
def catalog(monkeypatch):
    rows = [
        {"db_name": name, "db_type": db_type, "user_id": owner}
        for name, db_type, owner in [
            ("sales", "sqlite", "alice"),
            ("inventory", "mysql", "bob"),
            ("public_data", "mysql", ""),
            ("archive", "sqlite", None),
            ("auth", "sqlite", "alice"),
            ("dbgpt", "mysql", ""),
            ("test", "sqlite", "bob"),
            ("public", "sqlite", None),
        ]
    ]

    def get_db_list(db_name=None, user_id=None):
        return [
            row
            for row in rows
            if (not db_name or row["db_name"] == db_name)
            and (not user_id or row["user_id"] in (user_id, "", None))
        ]

    manager = SimpleNamespace(get_db_list=get_db_list)
    monkeypatch.setattr(api_v1, "CFG", SimpleNamespace(local_db_manager=manager))


@pytest.mark.asyncio
@pytest.mark.parametrize("owner,private_db", [("alice", "sales"), ("bob", "inventory")])
@pytest.mark.parametrize(
    "handler,selector",
    [
        (api_v1.resource_params_list, "database"),
        (api_v1.params_list, "chat_with_db_qa"),
        (api_v1.params_list, "chat_with_db_execute"),
        (api_v1.params_list, "chat_dashboard"),
    ],
)
async def test_datasource_params_match_visible_catalog(
    catalog, handler, selector, owner, private_db
):
    caller = UserRequest(user_id=owner)
    listing = await api_v1.db_connect_list(db_name=None, user_info=caller)
    assert {row["db_name"] for row in listing.data} == {
        private_db,
        "public_data",
        "archive",
    }

    options = await handler(selector, user_token=caller)
    assert options.success
    assert options.data == [
        {"param": row["db_name"], "type": row["db_type"]} for row in listing.data
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["sales", "inventory", "auth"])
async def test_visible_catalog_by_name(catalog, name):
    result = await api_v1.db_connect_list(name, UserRequest(user_id="alice"))
    assert result.data == (
        [{"db_name": "sales", "db_type": "sqlite", "user_id": "alice"}]
        if name == "sales"
        else []
    )


@pytest.mark.asyncio
async def test_normal_chat_has_no_datasource_options():
    result = await api_v1.params_list("chat_normal", UserRequest(user_id="alice"))
    assert result.success
    assert result.data is None
