import hashlib
import sys
from types import ModuleType

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import AsyncClient
from starlette.authentication import SimpleUser

from dbgpt.component import SystemApp
from dbgpt.core import StorageConversation
from dbgpt.core.interface.message import ConversationIdentifier
from dbgpt.core.interface.storage import InMemoryStorage
from dbgpt.storage.metadata import db
from dbgpt_serve.core import BaseServeConfig

from ..api.endpoints import get_service, init_endpoints, router
from ..api.schemas import ServeRequest
from ..config import ServeConfig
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
    "client, has_auth",
    [
        (
            {"app_caller": client_init_caller, "client_api_key": "mock_api_key_123"},
            True,
        ),
        ({"app_caller": client_init_caller, "client_api_key": "error_token"}, False),
    ],
    indirect=["client"],
)
async def test_api_auth(client: AsyncClient, has_auth: bool):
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
@pytest.mark.parametrize("use_api_key", [True, False])
def test_delete_and_clear_require_conversation_owner(
    system_app: SystemApp, path: str, monkeypatch, use_api_key: bool
):
    class _AgentCleanupDao:
        def delete_chat_message(self, conv_id: str):
            return True

    agent_db = ModuleType("dbgpt_serve.agent.db")
    agent_db.GptsConversationsDao = _AgentCleanupDao
    agent_db.GptsMessagesDao = _AgentCleanupDao
    monkeypatch.setitem(sys.modules, "dbgpt_serve.agent.db", agent_db)
    config = ServeConfig()
    if use_api_key:
        config.api_keys = "alice-test,bob-test,shared-test"
        config.api_key_owners = {
            hashlib.sha256(f"{name}-test".encode()).hexdigest(): name
            for name in ("alice", "bob", "revoked")
        }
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
    prefix = "/api/v1/serve/conversation" if use_api_key else ""
    app.include_router(router, prefix=prefix)
    path = prefix + path
    app.dependency_overrides[get_service] = lambda: service

    principal = None

    @app.middleware("http")
    async def set_principal(request, call_next):
        if not use_api_key and principal is not None:
            request.scope["user"] = principal
        return await call_next(request)

    with TestClient(app) as test_client:
        for headers in (
            {},
            {"user-id": "alice"},
            {"Authorization": "Bearer shared-test"},
            {"Authorization": "Bearer revoked-test"},
        ):
            response = test_client.post(
                path,
                params={"con_uid": "conv-owner", "sys_code": "tenant-a"},
                headers=headers,
            )
            assert response.status_code == 401

        if use_api_key:
            test_client.headers["Authorization"] = "Bearer bob-test"
        principal = SimpleUser("bob")
        non_owner_response = test_client.post(
            path,
            params={"con_uid": "conv-owner", "sys_code": "tenant-a"},
            headers={"user-id": "alice"},
        )
        conversation = conv_storage.load(
            ConversationIdentifier("conv-owner"), StorageConversation
        )
        assert non_owner_response.status_code == 404
        assert conversation is not None

        if use_api_key:
            test_client.headers["Authorization"] = "Bearer alice-test"
        principal = SimpleUser("alice")
        cross_tenant_response = test_client.post(
            path,
            params={"con_uid": "conv-owner", "sys_code": "tenant-b"},
        )
        conversation = conv_storage.load(
            ConversationIdentifier("conv-owner"), StorageConversation
        )
        assert cross_tenant_response.status_code == 404
        assert conversation is not None

        owner_response = test_client.post(
            path,
            params={"con_uid": "conv-owner", "sys_code": "tenant-a"},
        )
        conversation = conv_storage.load(
            ConversationIdentifier("conv-owner"), StorageConversation
        )
        assert owner_response.status_code == 200
        assert conversation is None
