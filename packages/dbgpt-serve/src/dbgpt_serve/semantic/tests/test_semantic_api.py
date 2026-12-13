"""S7 REST API smoke tests (TestClient over the semantic router)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dbgpt.storage.metadata import db
from dbgpt_serve.semantic.api import router
from dbgpt_serve.semantic.sync import SemanticSyncService
from dbgpt_serve.semantic.tests.test_semantic_phase12 import (
    TABLES_V1,
    FakeConnector,
)

P = "/api/v1/semantic"


def test_cited_metric_version_is_immutable_and_scoped(client):
    from dbgpt_serve.semantic.models import SemMetricEntity
    from dbgpt_serve.semantic.publisher import LoggingSink, SemanticPublisher
    from dbgpt_serve.semantic.service import SemanticService

    ds_id = (
        SemanticSyncService()
        .ensure_space("cited_api_conn", "citation case", "sqlite")
        .id
    )
    service = SemanticService(publisher=SemanticPublisher(LoggingSink()))
    metric = service.create_metric(
        ds_id,
        {
            "metric_name": "cited_version_case",
            "formula": "SUM(amount)",
            "metric_definition": (
                '{"unit":"CNY","lineage":{"sources":["orders.amount"]}}'
            ),
        },
    )
    service.publish_metric(metric.id)
    session = service._metric_dao.get_raw_session()
    try:
        row = session.get(SemMetricEntity, metric.id)
        row.formula = "UNPUBLISHED"
        session.commit()
    finally:
        session.close()
    url = f"{P}/spaces/{ds_id}/metrics/{metric.id}/versions"
    response = client.get(f"{url}/1")
    assert response.status_code == 200
    assert response.json()["data"]["metric"]["formula"] == "SUM(amount)"
    assert client.get(f"{url}/99").status_code == 404
    assert client.get(f"{url}/0").status_code == 400
    other = SemanticSyncService().ensure_space("citation_other", "other", "sqlite")
    assert (
        client.get(f"{P}/spaces/{other.id}/metrics/{metric.id}/versions/1").status_code
        == 404
    )


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    path = tmp_path_factory.mktemp("sem_api") / "sem.db"
    db.init_db(f"sqlite:///{path}")
    import dbgpt_serve.datasource.manages.connect_config_db  # noqa: F401
    import dbgpt_serve.semantic.models  # noqa: F401  (register tables)

    db.create_all()
    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _seed() -> int:
    sync = SemanticSyncService()
    space = sync.ensure_space("api_conn", "api_conn", "sqlite")
    sync.sync("api_conn", FakeConnector(TABLES_V1))
    return space.id


def test_list_spaces_empty_then_seeded(client):
    resp = client.get(f"{P}/spaces")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    before = len(body["data"])
    ds_id = _seed()
    resp = client.get(f"{P}/spaces")
    data = resp.json()["data"]
    assert len(data) == before + 1
    assert any(s["id"] == ds_id and s["status"] == "not_activated" for s in data)


def test_activate_and_coverage(client):
    ds_id = _seed()
    resp = client.post(
        f"{P}/spaces/{ds_id}/activate",
        json={"sampling_limit": 1, "embedding_model": "bge-large-zh"},
    )
    assert resp.status_code == 200
    payload = resp.json()["data"]
    assert payload["status"] == "activated"
    assert payload["whitelist"] == 1
    cov = client.get(f"{P}/spaces/{ds_id}/coverage").json()["data"]
    assert cov["tables"] == 2
    assert cov["whitelisted"] == 1


def test_tables_and_entries_review_flow(client):
    ds_id = _seed()
    tables = client.get(f"{P}/spaces/{ds_id}/tables").json()["data"]
    assert {t["table_name"] for t in tables} == {"orders", "users"}
    orders = next(t for t in tables if t["table_name"] == "orders")
    cols = client.get(
        f"{P}/tables/{orders['id']}/columns", params={"ds_id": ds_id}
    ).json()["data"]
    assert {c["column_name"] for c in cols} == {"id", "status", "amount"}

    from dbgpt_serve.semantic.service import SemanticService

    service = SemanticService()
    created = service.create_entry(
        ds_id,
        {
            "entry_type": "table",
            "target_id": orders["id"],
            "entry_name": "orders",
            "entry_comment": "order master table",
        },
        user="ckt",
    )
    entry_id = created["id"]
    drafts = client.get(
        f"{P}/spaces/{ds_id}/entries", params={"status": "draft"}
    ).json()["data"]
    assert any(e["id"] == entry_id for e in drafts)

    resp = client.post(
        f"{P}/entries/{entry_id}/review", json={"action": "confirm", "user": "ckt"}
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "published"
    bad = client.post(f"{P}/entries/{entry_id}/review", json={"action": "nope"})
    assert bad.status_code == 400


def test_metric_create_publish_and_rules(client):
    ds_id = _seed()
    resp = client.post(
        f"{P}/spaces/{ds_id}/metrics",
        json={"metric_name": "valid_gmv", "formula": "SUM(order_amount)"},
    )
    metric_id = resp.json()["data"]["id"]
    pub = client.post(f"{P}/metrics/{metric_id}/publish", json={"user": "ckt"})
    assert pub.json()["data"]["version"] == 1
    metrics = client.get(f"{P}/spaces/{ds_id}/metrics").json()["data"]
    row = next(m for m in metrics if m["id"] == metric_id)
    assert row["status"] == "published" and row["version"] == 1

    from dbgpt_serve.semantic.models import SemRuleEntity
    from dbgpt_serve.semantic.service import SemanticService

    session = SemanticService()._rule_dao.get_raw_session()
    rule = SemRuleEntity(ds_id=ds_id, rule_name="readonly", rule_type="readonly")
    session.add(rule)
    session.commit()
    rule_id = rule.id
    session.close()
    toggled = client.post(
        f"{P}/rules/{rule_id}/status", json={"status": "inactive"}
    ).json()["data"]
    assert toggled["status"] == "inactive"
    rules = client.get(f"{P}/spaces/{ds_id}/rules").json()["data"]
    assert any(r["id"] == rule_id and r["status"] == "inactive" for r in rules)


def test_backfill_without_datasources(client):
    resp = client.post(f"{P}/spaces/backfill")
    assert resp.status_code == 200
    assert resp.json()["data"]["synced"] == []


def test_activate_seeds_default_rules(client):
    sync = SemanticSyncService()
    space = sync.ensure_space("api_conn_rules", "api_conn_rules", "sqlite")
    sync.sync("api_conn_rules", FakeConnector(TABLES_V1))
    resp = client.post(f"{P}/spaces/{space.id}/activate", json={})
    assert resp.json()["data"]["rules_seeded"] == 6
    rules = client.get(f"{P}/spaces/{space.id}/rules").json()["data"]
    assert len(rules) == 6
    by_type = {r["rule_type"]: r for r in rules}
    assert by_type["readonly"]["status"] == "active"
    assert by_type["tenant_filter"]["status"] == "inactive"


def test_create_example_endpoint(client):
    ds_id = _seed()
    resp = client.post(
        f"{P}/spaces/{ds_id}/examples",
        json={"question": "q1", "sql_text": "SELECT 1", "source": "import"},
    )
    assert resp.status_code == 200
    examples = client.get(f"{P}/spaces/{ds_id}/examples").json()["data"]
    assert any(e["question"] == "q1" and e["source"] == "import" for e in examples)


def test_unknown_space_404(client):
    assert client.get(f"{P}/spaces/999999").status_code == 404


def test_manual_relation_without_foreign_keys_is_scoped_and_survives_sync(client):
    from dbgpt_serve.semantic.join_discovery import JoinDiscoverer

    ds_id = _seed()
    tables = client.get(f"{P}/spaces/{ds_id}/tables").json()["data"]
    left, right = tables
    left_col = client.get(
        f"{P}/tables/{left['id']}/columns", params={"ds_id": ds_id}
    ).json()["data"][0]
    right_col = client.get(
        f"{P}/tables/{right['id']}/columns", params={"ds_id": ds_id}
    ).json()["data"][0]
    url = f"{P}/spaces/{ds_id}/relations"
    payload = {
        "left_table_id": left["id"],
        "left_column_id": left_col["id"],
        "right_table_id": right["id"],
        "right_column_id": right_col["id"],
        "join_condition": "orders.id = users.id",
    }
    created = client.post(url, json=payload)
    assert created.status_code == 200
    relation_id = created.json()["data"]["id"]
    other = SemanticSyncService().ensure_space("maintenance_other", "other", "sqlite")
    assert (
        client.patch(
            f"{P}/spaces/{other.id}/relations/{relation_id}",
            json={"join_condition": "wrong"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            url, json={**payload, "left_column_id": right_col["id"]}
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"{url}/{relation_id}",
            json={"join_condition": "orders.id = users.id AND users.id > 0"},
        ).status_code
        == 200
    )
    SemanticSyncService().sync("api_conn", FakeConnector(TABLES_V1))
    JoinDiscoverer().discover(ds_id)
    row = next(r for r in client.get(url).json()["data"] if r["id"] == relation_id)
    assert row["provenance"] == "manual"
    assert row["left_column_name"] == left_col["column_name"]
    assert row["join_condition"].endswith("users.id > 0")
    assert client.delete(f"{url}/{relation_id}").status_code == 200
    JoinDiscoverer().discover(ds_id)
    assert not any(r["id"] == relation_id for r in client.get(url).json()["data"])


def test_metric_edit_delete_withdraws_index_but_retains_exact_citations(
    client, monkeypatch
):
    import dbgpt_serve.semantic.api as api
    from dbgpt_serve.semantic.publisher import LoggingSink, SemanticPublisher
    from dbgpt_serve.semantic.service import SemanticService

    sink = LoggingSink()
    service = SemanticService(publisher=SemanticPublisher(sink))
    monkeypatch.setattr(api, "_service", service)
    ds_id = _seed()
    url = f"{P}/spaces/{ds_id}/metrics"
    created = client.post(
        url, json={"metric_name": "maintained_revenue", "formula": "SUM(amount)"}
    )
    metric_id = created.json()["data"]["id"]
    assert client.post(f"{P}/metrics/{metric_id}/publish", json={}).status_code == 200
    assert sink.spaces["semantic::api_conn"]
    assert (
        client.patch(
            f"{url}/{metric_id}", json={"formula": "SUM(amount) / 100"}
        ).status_code
        == 200
    )
    assert sink.spaces["semantic::api_conn"] == []
    version_url = f"{url}/{metric_id}/versions"
    assert (
        client.get(f"{version_url}/1").json()["data"]["metric"]["formula"]
        == "SUM(amount)"
    )
    assert (
        client.post(f"{P}/metrics/{metric_id}/publish", json={}).json()["data"][
            "version"
        ]
        == 2
    )
    assert (
        client.get(f"{version_url}/2").json()["data"]["metric"]["formula"]
        == "SUM(amount) / 100"
    )
    assert client.delete(f"{url}/{metric_id}").status_code == 200
    assert not any(m["id"] == metric_id for m in client.get(url).json()["data"])
    assert sink.spaces["semantic::api_conn"] == []
    assert client.get(f"{version_url}/1").status_code == 200
    assert client.post(f"{P}/metrics/{metric_id}/publish", json={}).status_code == 404


def test_entry_example_rule_maintenance_and_validation(client):
    ds_id = _seed()
    table = client.get(f"{P}/spaces/{ds_id}/tables").json()["data"][0]
    for kind, payload, updates in [
        (
            "entries",
            {
                "entry_type": "table",
                "target_id": table["id"],
                "entry_name": "人工订单释义",
                "synonyms": ["销售订单"],
            },
            {"entry_comment": "统计已付款订单"},
        ),
        (
            "examples",
            {
                "question": "订单数",
                "sql_text": "SELECT COUNT(*) FROM orders",
                "status": "draft",
            },
            {"sql_text": "SELECT 1", "explanation": "手动校准"},
        ),
        (
            "rules",
            {
                "rule_name": "有效订单过滤",
                "rule_type": "soft_delete",
                "rule_definition": "is_deleted=0",
                "priority": 50,
            },
            {
                "rule_condition": "查询订单时",
                "rule_action": "过滤软删除行",
                "status": "inactive",
            },
        ),
    ]:
        url = f"{P}/spaces/{ds_id}/{kind}"
        response = client.post(url, json=payload)
        assert response.status_code == 200, response.text
        asset_id = response.json()["data"]["id"]
        assert client.patch(f"{url}/{asset_id}", json=updates).status_code == 200
        row = next(r for r in client.get(url).json()["data"] if r["id"] == asset_id)
        assert all(row[key] == value for key, value in updates.items())
        assert client.delete(f"{url}/{asset_id}").status_code == 200
        assert not any(r["id"] == asset_id for r in client.get(url).json()["data"])
        assert client.patch(f"{url}/{asset_id}", json=updates).status_code == 404
    assert client.post(f"{P}/spaces/{ds_id}/rules", json={}).status_code == 400
    assert (
        client.post(
            f"{P}/spaces/999999/examples",
            json={"question": "q", "sql_text": "SELECT 1"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{P}/spaces/{ds_id}/entries",
            json={
                "entry_type": "table",
                "target_id": table["id"],
                "entry_name": "invalid",
                "synonyms": [123],
            },
        ).status_code
        == 400
    )
