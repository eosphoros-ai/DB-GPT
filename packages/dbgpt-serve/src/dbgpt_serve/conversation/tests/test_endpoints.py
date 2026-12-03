import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import AsyncClient

from dbgpt.component import SystemApp
from dbgpt.storage.metadata import db
from dbgpt_serve.core import BaseServeConfig
from dbgpt_serve.core.tests.conftest import (  # noqa: F401
    asystem_app,
    client,
    config,
    system_app,
)

from ..api.endpoints import init_endpoints, router
from ..config import SERVE_CONFIG_KEY_PREFIX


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


class _HistoryService:
    class config:
        api_keys = None

    def __init__(self):
        self.requests = []

    def is_conversation_owner(self, conv_uid, user_name, sys_code=None):
        return (
            conv_uid == "conv-owner"
            and user_name == "alice"
            and sys_code in (None, "tenant-a")
        ) or (conv_uid == "conv-default" and user_name == "001")

    def get_history_messages(self, request):
        from ..api.schemas import MessageVo

        self.requests.append(request)
        return [
            MessageVo(role="human", context="owner transcript", order=1, model_name="m")
        ]


def test_history_messages_require_conversation_owner():
    from ..api import endpoints

    service = _HistoryService()
    app = FastAPI()
    app.include_router(endpoints.router)
    app.dependency_overrides[endpoints.get_service] = lambda: service

    with TestClient(app) as test_client:
        owner_response = test_client.get(
            "/messages/history",
            params={"con_uid": "conv-owner", "sys_code": "tenant-a"},
            headers={"user-id": "alice"},
        )
        non_owner_response = test_client.get(
            "/messages/history",
            params={"con_uid": "conv-owner", "sys_code": "tenant-a"},
            headers={"user-id": "bob"},
        )
        cross_tenant_response = test_client.get(
            "/messages/history",
            params={"con_uid": "conv-owner", "sys_code": "tenant-b"},
            headers={"user-id": "alice"},
        )
        default_user_response = test_client.get(
            "/messages/history",
            params={"con_uid": "conv-default"},
        )

    assert owner_response.status_code == 200
    assert owner_response.json()["data"][0]["context"] == "owner transcript"
    assert non_owner_response.status_code == 404
    assert cross_tenant_response.status_code == 404
    assert default_user_response.status_code == 200
    assert len(service.requests) == 2
    owner_request = service.requests[0]
    assert owner_request.conv_uid == "conv-owner"
    assert owner_request.user_name == "alice"
    assert owner_request.sys_code == "tenant-a"
