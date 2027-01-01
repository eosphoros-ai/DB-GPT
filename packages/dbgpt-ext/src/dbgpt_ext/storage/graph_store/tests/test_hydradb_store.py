"""Unit tests for the HydraDB graph store. No server required."""

import os

import pytest

from dbgpt_ext.storage.graph_store.factory import GraphStoreFactory
from dbgpt_ext.storage.graph_store.hydradb_store import (
    HydraDBStore,
    HydraDBStoreConfig,
    edge_key,
    scoped_database,
    stable_int_id,
    vertex_key,
)
from dbgpt_ext.storage.knowledge_graph.community.factory import (
    GraphStoreAdapterFactory,
)
from dbgpt_ext.storage.knowledge_graph.community.hydradb_store_adapter import (
    HydraDBStoreAdapter,
)


class _Conn:
    def __init__(self):
        self.calls = []
        self._closed = False

    def run(self, query, **params):
        self.calls.append((query, params))
        return []

    def close(self):
        self._closed = True


def _connect(**kwargs):
    conn = _Conn()
    conn.kwargs = kwargs
    _connect.seen = kwargs
    return conn


def test_stable_ids_are_non_negative_and_stable():
    first = vertex_key("entity", "Alice")
    assert first == vertex_key("entity", "Alice")
    assert first != vertex_key("chunk", "Alice")
    assert first != vertex_key("entity", "Bob")
    assert 0 <= first < 2**63
    assert 0 <= stable_int_id("") < 2**63
    knows = edge_key("relation", "Alice", "Bob", "knows")
    works = edge_key("relation", "Alice", "Bob", "works_with")
    assert knows != works
    assert knows == edge_key("relation", "Alice", "Bob", "knows")
    assert 0 <= knows < 2**63


def test_config_type_name():
    assert HydraDBStoreConfig.get_type_value() == "hydradb"
    config = HydraDBStoreConfig()
    assert config.database == "default"
    assert config.port == 7687
    assert config.enable_similarity_search is False


def test_env_fallback_when_config_values_are_empty(monkeypatch):
    monkeypatch.setattr(
        "dbgpt_ext.storage.graph_store.hydradb_store.HydraDBConnector.connect",
        _connect,
    )
    monkeypatch.setenv("HYDRADB_HOST", "db.internal")
    monkeypatch.setenv("HYDRADB_PORT", "7688")
    monkeypatch.setenv("HYDRADB_USER", "someone")
    monkeypatch.setenv("HYDRADB_TOKEN", "tok")
    monkeypatch.setenv("HYDRADB_PASSWORD", "other")
    monkeypatch.setenv("HYDRADB_DATABASE", "graphs")
    store = HydraDBStore(
        HydraDBStoreConfig(
            host="",
            port=0,
            username="",
            password="",
            database="",
        )
    )
    assert store._host == "db.internal"
    assert store._port == 7688
    assert store._username == "someone"
    assert store._password == "tok"
    assert store._database == "graphs"
    assert _connect.seen["password"] == "tok"
    assert store.is_exist("knowledge-space") is True


def test_config_password_wins_over_env(monkeypatch):
    monkeypatch.setattr(
        "dbgpt_ext.storage.graph_store.hydradb_store.HydraDBConnector.connect",
        _connect,
    )
    monkeypatch.setenv("HYDRADB_TOKEN", "from-env")
    store = HydraDBStore(HydraDBStoreConfig(password="from-config"))
    assert store._password == "from-config"
    assert store._host == "127.0.0.1"


def test_factory_returns_store_and_adapter(monkeypatch):
    monkeypatch.setattr(
        "dbgpt_ext.storage.graph_store.hydradb_store.HydraDBConnector.connect",
        _connect,
    )
    store = GraphStoreFactory.create(
        "HydraDB",
        graph_config={"password": "t", "database": "default"},
    )
    assert isinstance(store, HydraDBStore)
    adapter = GraphStoreAdapterFactory.create(store)
    assert isinstance(adapter, HydraDBStoreAdapter)

    again = GraphStoreFactory.create("hydradb", graph_config={"password": "t"})
    assert isinstance(again, HydraDBStore)


def test_factory_rejects_unknown_type():
    with pytest.raises(Exception, match="not supported"):
        GraphStoreFactory.create("not-a-store")


def test_missing_username_is_rejected(monkeypatch):
    monkeypatch.delenv("HYDRADB_USER", raising=False)
    # connect is the real one only if we don't mock; call it directly.
    from dbgpt_ext.storage.graph_store.hydradb_store import HydraDBConnector

    with pytest.raises(ValueError, match="non-empty username"):
        HydraDBConnector.connect("127.0.0.1", 7687, "", "token", "default")


def test_space_name_selects_a_tenant_database(monkeypatch):
    monkeypatch.setattr(
        "dbgpt_ext.storage.graph_store.hydradb_store.HydraDBConnector.connect",
        _connect,
    )
    config = HydraDBStoreConfig(password="t", database="default")
    config.name = "space-a"
    store = HydraDBStore(config)
    assert store._database == scoped_database("default", "space-a")
    assert store._database != "default"
    assert _connect.seen["database"] == store._database


def test_similarity_search_stays_false_when_env_requests_it(monkeypatch):
    monkeypatch.setattr(
        "dbgpt_ext.storage.graph_store.hydradb_store.HydraDBConnector.connect",
        _connect,
    )
    monkeypatch.setenv("SIMILARITY_SEARCH_ENABLED", "true")
    store = HydraDBStore(
        HydraDBStoreConfig(password="t", enable_similarity_search=True)
    )
    assert store.enable_similarity_search is False


def test_password_falls_back_to_hydradb_password(monkeypatch):
    monkeypatch.setattr(
        "dbgpt_ext.storage.graph_store.hydradb_store.HydraDBConnector.connect",
        _connect,
    )
    monkeypatch.delenv("HYDRADB_TOKEN", raising=False)
    monkeypatch.setenv("HYDRADB_PASSWORD", "legacy")
    store = HydraDBStore(HydraDBStoreConfig(password=""))
    assert store._password == "legacy"
    assert os.environ["HYDRADB_PASSWORD"] == "legacy"
