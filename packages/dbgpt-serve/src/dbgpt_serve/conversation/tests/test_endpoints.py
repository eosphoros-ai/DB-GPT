import sys
from types import ModuleType

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import AsyncClient

from dbgpt.component import SystemApp
from dbgpt.core import StorageConversation
from dbgpt.core.interface.message import ConversationIdentifier
from dbgpt.core.interface.storage import InMemoryStorage
from dbgpt.storage.metadata import db
from dbgpt_serve.core import BaseServeConfig
from dbgpt_serve.core.tests.conftest import (  # noqa: F401
    asystem_app,
    client,
    config,
    system_app,
)

from ..api.endpoints import get_service, init_endpoints, router
from ..api.schemas import ServeRequest
from ..config import SERVE_CONFIG_KEY_PREFIX
from ..service.service import Service


@pytest.fixture(autouse=True)
def setup_and_teardown():
    db.init_db("sqlite:///:memory:")
    db.create_all()

    yield


def client_init_caller(app: FastAPI, system_app: SystemApp, config: BaseServeConfig):
    app.include_router(router)
    init_endpoints(system_app, config)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client, asystem_app, has_auth",
    [
        (
            {
                "app_caller": client_init_caller,
                "client_api_key": "test_token1",
            },
            {
                "app_config": {
                    f"{SERVE_CONFIG_KEY_PREFIX}api_keys": "test_token1,test_token2"
                }
            },
            True,
        ),
        (
            {
                "app_caller": client_init_caller,
                "client_api_key": "error_token",
            },
            {
                "app_config": {
                    f"{SERVE_CONFIG_KEY_PREFIX}api_keys": "test_token1,test_token2"
                }
            },
            False,
        ),
    ],
    indirect=["client", "asystem_app"],
)
async def test_api_health(client: AsyncClient, asystem_app, has_auth: bool):
    response = await client.get("/test_auth")
    if has_auth:
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
    else:
        assert response.status_code == 401
        assert response.json() == {
            "detail": {
                "error": {
                    "message": "",
                    "type": "invalid_request_error",
                    "param": None,
                    "code": "invalid_api_key",
                }
            }
        }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client", [{"app_caller": client_init_caller}], indirect=["client"]
)
async def test_api_health(client: AsyncClient):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client", [{"app_caller": client_init_caller}], indirect=["client"]
)
async def test_api_create(client: AsyncClient):
    # TODO: add your test case
    pass


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client", [{"app_caller": client_init_caller}], indirect=["client"]
)
async def test_api_update(client: AsyncClient):
    # TODO: implement your test case
    pass


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client", [{"app_caller": client_init_caller}], indirect=["client"]
)
async def test_api_query(client: AsyncClient):
    # TODO: implement your test case
    pass


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "client", [{"app_caller": client_init_caller}], indirect=["client"]
)
async def test_api_query_by_page(client: AsyncClient):
    # TODO: implement your test case
    pass


# Add more test cases according to your own logic


@pytest.mark.parametrize("path", ["/delete", "/clear"])
def test_delete_and_clear_require_conversation_owner(
    system_app: SystemApp, config: BaseServeConfig, path: str, monkeypatch
):
    class _AgentCleanupDao:
        def delete_chat_message(self, conv_id: str):
            return True

    agent_db = ModuleType("dbgpt_serve.agent.db")
    agent_db.GptsConversationsDao = _AgentCleanupDao
    agent_db.GptsMessagesDao = _AgentCleanupDao
    monkeypatch.setitem(sys.modules, "dbgpt_serve.agent.db", agent_db)
    config.api_keys = None
    conv_storage = InMemoryStorage()
    message_storage = InMemoryStorage()
    service = Service(
        system_app,
        config,
        storage=conv_storage,
        message_storage=message_storage,
    )
    service.init_app(system_app)
    service.create_storage_conv(
        ServeRequest(
            conv_uid="conv-owner",
            chat_mode="chat_normal",
            user_name="alice",
            sys_code="tenant-a",
        ),
        load_message=False,
    ).save_to_storage()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: service

    with TestClient(app) as test_client:
        non_owner_response = test_client.post(
            path,
            params={"con_uid": "conv-owner", "sys_code": "tenant-a"},
            headers={"user-id": "bob"},
        )
        conversation = conv_storage.load(
            ConversationIdentifier("conv-owner"), StorageConversation
        )
        assert non_owner_response.status_code == 404
        assert conversation is not None

        cross_tenant_response = test_client.post(
            path,
            params={"con_uid": "conv-owner", "sys_code": "tenant-b"},
            headers={"user-id": "alice"},
        )
        conversation = conv_storage.load(
            ConversationIdentifier("conv-owner"), StorageConversation
        )
        assert cross_tenant_response.status_code == 404
        assert conversation is not None

        owner_response = test_client.post(
            path,
            params={"con_uid": "conv-owner", "sys_code": "tenant-a"},
            headers={"user-id": "alice"},
        )
        conversation = conv_storage.load(
            ConversationIdentifier("conv-owner"), StorageConversation
        )
        assert owner_response.status_code == 200
        assert conversation is None
