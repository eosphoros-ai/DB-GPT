"""Regression tests for retiring the legacy Agent plugin market."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dbgpt.agent.resource.base import ResourceType
from dbgpt.agent.resource.manage import ResourceManager
from dbgpt.agent.resource.tool.autogpt import plugins_util
from dbgpt.agent.resource.tool.pack import AutoGPTPluginToolPack
from dbgpt.component import SystemApp
from dbgpt_app import dbgpt_server
from dbgpt_serve.agent.hub import controller
from dbgpt_serve.agent.resource import plugin
from dbgpt_serve.dbgpts.hub import serve as dbgpts_hub
from dbgpt_serve.dbgpts.my import serve as dbgpts_my
from dbgpt_serve.plugins import serve as suites


def test_only_legacy_agent_market_routes_are_removed(monkeypatch):
    app = FastAPI()
    system_app = SystemApp(app)
    system_app.register_instance(controller.ModulePlugin())
    for module in (dbgpts_hub, dbgpts_my, suites):
        # Register the real routers without binding global services to the test app.
        monkeypatch.setattr(module, "init_endpoints", Mock())
        system_app.register(module.Serve)

    retired = {
        "/api/v1/agent/hub/update",
        "/api/v1/agent/query",
        "/api/v1/agent/my",
        "/api/v1/agent/install",
        "/api/v1/agent/uninstall",
        "/api/v1/personal/agent/upload",
    }
    paths = app.openapi()["paths"]
    assert retired.isdisjoint(paths)
    assert "post" in paths["/api/v1/serve/dbgpts/hub/query_page"]
    assert "post" in paths["/api/v1/serve/dbgpts/my/query_page"]
    assert "get" in paths["/api/v1/suites"]
    with TestClient(app) as client:
        for path in retired:
            assert client.post(path).status_code == 404


@pytest.mark.asyncio
async def test_only_explicit_plugin_packs_load_archives(tmp_path, monkeypatch):
    archive = tmp_path / "existing.zip"
    archive.touch()
    scan_file = Mock(return_value=[])
    monkeypatch.setattr(plugins_util, "scan_plugin_file", scan_file)
    monkeypatch.setattr(controller, "PLUGINS_DIR", str(tmp_path), raising=False)

    system_app = SystemApp(FastAPI())
    monkeypatch.setattr(plugin.CFG, "SYSTEM_APP", system_app)
    system_app.register_instance(controller.ModulePlugin())
    manager = ResourceManager(system_app)
    manager.register_resource(plugin.PluginToolPack, resource_type=ResourceType.Tool)
    resources = manager.get_supported_resources(version="v1")
    assert resources == {"tool(autogpt_plugins)": []}
    scan_file.assert_not_called()

    await AutoGPTPluginToolPack(str(tmp_path)).preload_resource()
    scan_file.assert_called_once_with(archive)


@pytest.mark.parametrize(
    "new_web_ui,retired_page", [(True, "/construct/agent/"), (False, "/agent/")]
)
def test_agent_market_is_removed_from_bundled_ui(
    new_web_ui, retired_page, tmp_path, monkeypatch
):
    monkeypatch.setattr(dbgpt_server, "STATIC_MESSAGE_IMG_PATH", str(tmp_path))
    app = FastAPI()
    config = SimpleNamespace(
        service=SimpleNamespace(web=SimpleNamespace(new_web_ui=new_web_ui))
    )
    dbgpt_server.mount_static_files(app, config)
    with TestClient(app) as client:
        assert client.get(retired_page).status_code == 404
        home = client.get("/")
        assert home.status_code == 200
        assert f'href="{retired_page}"' not in home.text
        if new_web_ui:
            assert client.get("/construct/dbgpts/").status_code == 200
            assert client.get("/construct/suites/").status_code == 200
