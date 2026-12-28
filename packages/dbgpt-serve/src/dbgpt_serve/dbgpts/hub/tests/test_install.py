from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dbgpt.component import SystemApp
from dbgpt.util.dbgpts import loader, repo
from dbgpt.util.executor_utils import DefaultExecutorFactory
from dbgpt_serve.dbgpts.my.service import service as my

from ..api import endpoints
from ..config import ServeConfig
from ..service.service import Service


@pytest.fixture
def install_client(tmp_path, monkeypatch):
    app = FastAPI()
    app.include_router(endpoints.router)
    system = SystemApp(app)
    monkeypatch.setattr(endpoints, "global_system_app", system)
    config = ServeConfig()
    system.register(Service, config=config, dao=Mock())
    dao = Mock()
    dao.get_one.return_value = None
    system.register(my.Service, config=my.ServeConfig(), dao=dao)
    monkeypatch.setattr(repo, "DBGPTS_REPO_HOME", tmp_path)
    install = Mock()
    metadata = Mock(return_value=Mock(version="1.0"))
    monkeypatch.setattr(my, "inner_copy_and_install", install)
    monkeypatch.setattr(loader, "parse_package_metadata", metadata)
    with system.register(DefaultExecutorFactory).create(), TestClient(app) as client:
        yield client, config, install, metadata


@pytest.mark.parametrize(
    "api_keys, token, channel, expected_status",
    [
        (None, None, "eosphoros/dbgpts", 200),
        ("first,second", "second", "team/custom", 200),
        ("first,second", None, "team/custom", 401),
        ("first,second", "invalid", "team/custom", 401),
    ],
)
def test_install_uses_server_source_and_api_keys(
    install_client, tmp_path, api_keys, token, channel, expected_status
):
    client, config, install, metadata = install_client
    config.api_keys = api_keys
    source = tmp_path / channel / "workflow" / "demo-flow"
    source.mkdir(parents=True)
    (source / "dbgpts.toml").touch()
    request = {"name": "demo-flow", "type": "workflow", "storage_channel": channel}
    if not token:
        # Older clients send the entire Hub record, including a path.
        uploads = tmp_path / "uploads"
        uploads.mkdir()
        (uploads / "dbgpts.toml").touch()
        request["storage_url"] = str(uploads)
    response = client.post(
        "/install",
        json=request,
        headers={"Authorization": f"Bearer {token}"} if token else {},
    )
    assert response.status_code == expected_status
    if expected_status == 401:
        install.assert_not_called()
        metadata.assert_not_called()
    else:
        assert response.json()["success"] is True
        install.assert_called_once_with(channel, "demo-flow", source.resolve())
        assert metadata.call_args.args[0].root == str(source.resolve())


def test_install_rejects_unregistered_source_before_build(install_client, tmp_path):
    client, _, install, metadata = install_client
    (tmp_path / "dbgpts.toml").touch()
    response = client.post(
        "/install",
        json={
            "name": "demo-flow",
            "type": "workflow",
            "storage_channel": "unknown/repo",
            "storage_url": str(tmp_path),
        },
    )
    assert response.json()["err_code"] == "E0021"
    install.assert_not_called()
    metadata.assert_not_called()
