from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ..api import endpoints
from ..config import ServeConfig
from ..service.service import Service


@pytest.mark.parametrize(
    "api_keys, token, expected_status",
    [
        (None, None, 200),
        ("first,second", "second", 200),
        ("first,second", None, 401),
        ("first,second", "invalid", 401),
    ],
)
def test_uninstall_respects_api_keys(api_keys, token, expected_status, monkeypatch):
    app = FastAPI()
    app.include_router(endpoints.router)
    service = Mock(spec=Service)
    service.config = ServeConfig(api_keys=api_keys)
    app.dependency_overrides[endpoints.get_service] = lambda: service
    dispatch = AsyncMock()
    monkeypatch.setattr(endpoints, "blocking_func_to_async", dispatch)

    with TestClient(app) as client:
        response = client.post(
            "/uninstall",
            params={"name": "demo-agent", "type": "agent"},
            headers={"Authorization": f"Bearer {token}"} if token else {},
        )

    assert response.status_code == expected_status
    if expected_status == 401:
        dispatch.assert_not_awaited()
    else:
        assert response.json()["success"] is True
        dispatch.assert_awaited_once_with(
            endpoints.global_system_app,
            service.uninstall_gpts,
            name="demo-agent",
            type="agent",
            user_name=None,
        )
