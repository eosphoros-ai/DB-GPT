import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from dbgpt.component import SystemApp
from dbgpt.storage.metadata import db
from dbgpt.util import PaginationResult

from ..api.schemas import ServerResponse
from ..config import ServeConfig
from ..serve import Serve


@pytest.fixture(autouse=True)
def setup_and_teardown():
    db.init_db("sqlite:///:memory:")
    db.create_all()

    yield


def _prompt_client(prefix: str, api_keys: str | None = None) -> AsyncClient:
    app = FastAPI()
    config = ServeConfig(
        api_keys=api_keys, default_user="dbgpt", default_sys_code="dbgpt"
    )
    SystemApp(app).register(Serve, api_prefix=prefix, config=config)
    return AsyncClient(
        transport=ASGITransport(app=app), base_url=f"http://test{prefix}/"
    )


@pytest_asyncio.fixture(name="client")
async def default_client():
    async with _prompt_client("/prompt") as client:
        yield client


async def _create_and_validate(
    client: AsyncClient, sys_code: str, content: str, expect_id: int = 1, **kwargs
):
    req_json = {"sys_code": sys_code, "content": content}
    req_json.update(kwargs)
    response = await client.post("/add", json=req_json)
    assert response.status_code == 200
    json_res = response.json()
    assert "success" in json_res and json_res["success"]
    assert "data" in json_res and json_res["data"]
    data = json_res["data"]
    res_obj = ServerResponse(**data)
    assert res_obj.id == expect_id
    assert res_obj.sys_code == sys_code
    assert res_obj.content == content


@pytest.mark.asyncio
async def test_api_create(client: AsyncClient):
    await _create_and_validate(client, "test", "test")


@pytest.mark.asyncio
async def test_api_update(client: AsyncClient):
    await _create_and_validate(client, "test", "test")

    response = await client.post("/update", json={"id": 1, "content": "test2"})
    assert response.status_code == 200
    json_res = response.json()
    assert "success" in json_res and json_res["success"]
    assert "data" in json_res and json_res["data"]
    data = json_res["data"]
    res_obj = ServerResponse(**data)
    assert res_obj.id == 1
    assert res_obj.sys_code == "test"
    assert res_obj.content == "test2"


@pytest.mark.asyncio
async def test_api_query(client: AsyncClient):
    for i in range(10):
        await _create_and_validate(
            client, "test", f"test{i}", expect_id=i + 1, prompt_name=f"prompt_name_{i}"
        )
    response = await client.post("/list", json={"sys_code": "test"})
    assert response.status_code == 200
    json_res = response.json()
    assert "success" in json_res and json_res["success"]
    assert "data" in json_res and json_res["data"]
    data = json_res["data"]
    assert len(data) == 10
    res_obj = ServerResponse(**data[0])
    assert res_obj.id == 1
    assert res_obj.sys_code == "test"
    assert res_obj.content == "test0"


@pytest.mark.asyncio
async def test_api_query_by_page(client: AsyncClient):
    for i in range(10):
        await _create_and_validate(
            client, "test", f"test{i}", expect_id=i + 1, prompt_name=f"prompt_name_{i}"
        )
    response = await client.post(
        "/query_page", params={"page": 1, "page_size": 5}, json={"sys_code": "test"}
    )
    assert response.status_code == 200
    json_res = response.json()
    assert "success" in json_res and json_res["success"]
    assert "data" in json_res and json_res["data"]
    data = json_res["data"]
    page_result: PaginationResult = PaginationResult(**data)
    assert page_result.total_count == 10
    assert page_result.total_pages == 2
    assert page_result.page == 1
    assert page_result.page_size == 5
    assert len(page_result.items) == 5


@pytest.mark.asyncio
async def test_configured_keys_protect_management_and_debug():
    async with _prompt_client("/prompt", "first-key, second-key") as client:
        health = await client.get("health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        missing = await client.post("add", json={"content": "must not be saved"})
        assert missing.status_code == 401
        wrong = await client.post(
            "template/debug",
            json={"user_input": "hello"},
            headers={"Authorization": "Bearer wrong-key"},
        )
        assert wrong.status_code == 401

        client.headers["Authorization"] = "Bearer first-key"
        await _create_and_validate(client, "test", "permitted", prompt_name="example")
        client.headers["Authorization"] = "Bearer second-key"
        prompts = await client.post("list", json={})
        assert prompts.status_code == 200
        assert [row["content"] for row in prompts.json()["data"]] == ["permitted"]


@pytest.mark.asyncio
async def test_legacy_v1_client_does_not_need_a_prompt_key():
    async with _prompt_client("/api/v1/serve/prompt", "service-key") as client:
        await _create_and_validate(client, "test", "legacy", prompt_name="example")
        # Legacy clients may already use Authorization for their upstream gateway.
        client.headers["Authorization"] = "Bearer upstream-credential"
        prompts = await client.post("list", json={})
        assert prompts.status_code == 200
        assert [row["content"] for row in prompts.json()["data"]] == ["legacy"]
