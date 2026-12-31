"""Lifecycle, concurrency, and event-loop tests for ConnectorManager caching."""

import asyncio
import sqlite3
import threading
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import text

from dbgpt.component import SystemApp
from dbgpt.storage.metadata.db_manager import DatabaseManager
from dbgpt.util.executor_utils import DefaultExecutorFactory
from dbgpt_ext.datasource.rdbms.conn_sqlite import SQLiteConnector
from dbgpt_serve.datasource.api.schemas import DatasourceCreateRequest
from dbgpt_serve.datasource.config import ServeConfig
from dbgpt_serve.datasource.manages import ConnectorManager
from dbgpt_serve.datasource.manages.connect_config_db import (
    ConnectConfigDao,
    ConnectConfigEntity,
)
from dbgpt_serve.datasource.manages.db_conn_info import DBConfig
from dbgpt_serve.datasource.service.service import Service


def _make_sqlite_db(path: Path, marker: str) -> str:
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE marker (val TEXT NOT NULL)")
        conn.execute("INSERT INTO marker (val) VALUES (?)", (marker,))
        conn.commit()
    finally:
        conn.close()
    return str(path)


def _read_marker(connector: SQLiteConnector) -> str:
    with connector.session_scope() as session:
        row = session.execute(text("SELECT val FROM marker")).fetchone()
    assert row is not None
    return row[0]


@pytest.fixture()
def env(tmp_path: Path):
    db_a = _make_sqlite_db(tmp_path / "db_a.sqlite", "MARKER_A")
    db_b = _make_sqlite_db(tmp_path / "db_b.sqlite", "MARKER_B")

    dbm = DatabaseManager()
    dbm.init_db(f"sqlite:///{tmp_path / 'meta.db'}")
    ConnectConfigEntity.__table__.create(dbm.engine)
    dao = ConnectConfigDao(db_manager=dbm)

    system_app = SystemApp()
    executor_factory = DefaultExecutorFactory(system_app, max_workers=2)
    system_app.register_instance(executor_factory)

    manager = ConnectorManager(system_app)
    manager.storage = dao
    manager._db_summary_client = Mock()
    system_app.register_instance(manager)

    service = Service(system_app, ServeConfig(), dao)
    service._db_summary_client = manager._db_summary_client

    try:
        yield {
            "db_a": db_a,
            "db_b": db_b,
            "dao": dao,
            "manager": manager,
            "service": service,
            "system_app": system_app,
            "executor": executor_factory.create(),
        }
    finally:
        manager.clear_connector_cache()
        executor_factory.create().shutdown(wait=True)
        dbm.engine.dispose()


def test_delete_db_evicts_cached_connector(env):
    manager: ConnectorManager = env["manager"]
    env["dao"].add_file_db("sales", "sqlite", env["db_a"])

    first = manager.get_connector("sales")
    assert _read_marker(first) == "MARKER_A"

    manager.delete_db("sales")

    with pytest.raises(Exception):
        manager.get_connector("sales")


def test_reregister_same_name_serves_new_database(env):
    manager: ConnectorManager = env["manager"]
    env["dao"].add_file_db("sales", "sqlite", env["db_a"])

    assert _read_marker(manager.get_connector("sales")) == "MARKER_A"

    manager.delete_db("sales")
    manager.add_db(
        DBConfig(
            db_type="sqlite",
            db_name="sales",
            file_path=env["db_b"],
            comment="rebound",
        )
    )

    rebound = manager.get_connector("sales")
    assert _read_marker(rebound) == "MARKER_B"


def test_edit_db_evicts_cached_connector(env):
    manager: ConnectorManager = env["manager"]
    env["dao"].add_file_db("sales", "sqlite", env["db_a"])

    assert _read_marker(manager.get_connector("sales")) == "MARKER_A"

    manager.edit_db(
        DBConfig(
            db_type="sqlite",
            db_name="sales",
            file_path=env["db_b"],
            comment="updated",
        )
    )

    updated = manager.get_connector("sales")
    assert _read_marker(updated) == "MARKER_B"


def test_service_create_invalidates_stale_cached_connector(
    env, tmp_path: Path, monkeypatch
):
    monkeypatch.setattr("dbgpt_serve.semantic.sync.semantic_auto_register", Mock())
    manager: ConnectorManager = env["manager"]
    service: Service = env["service"]
    dir_a = tmp_path / "dir_a"
    dir_b = tmp_path / "dir_b"
    dir_a.mkdir()
    dir_b.mkdir()
    same_name_a = _make_sqlite_db(dir_a / "sales.sqlite", "MARKER_A")
    same_name_b = _make_sqlite_db(dir_b / "sales.sqlite", "MARKER_B")

    created = service.create(
        DatasourceCreateRequest(
            type="sqlite",
            params={"path": same_name_a},
            description="initial via serve API",
        )
    )
    db_name = created.db_name
    assert _read_marker(manager.get_connector(db_name)) == "MARKER_A"

    # Simulate an out-of-band row deletion leaving a stale cache entry
    env["dao"].delete_db(db_name)
    service.create(
        DatasourceCreateRequest(
            type="sqlite",
            params={"path": same_name_b},
            description="recreated via serve API",
        )
    )

    recreated = manager.get_connector(db_name)
    assert _read_marker(recreated) == "MARKER_B"


@pytest.mark.parametrize("mutation", ["delete_db", "edit_db", "invalidate_connector"])
def test_inflight_build_does_not_republish_stale_connector(env, monkeypatch, mutation):
    manager: ConnectorManager = env["manager"]
    env["dao"].add_file_db("sales", "sqlite", env["db_a"])

    entered_build = threading.Event()
    release_build = threading.Event()
    original_build = manager._build_connector
    build_calls = 0

    def slow_first_build(db_name: str):
        nonlocal build_calls
        build_calls += 1
        conn = original_build(db_name)
        if build_calls == 1:
            entered_build.set()
            assert release_build.wait(timeout=5.0)
        return conn

    monkeypatch.setattr(manager, "_build_connector", slow_first_build)

    results = []
    errors = []

    def worker():
        try:
            results.append(manager.get_connector("sales"))
        except Exception as exc:  # pragma: no cover - diagnostic
            errors.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    assert entered_build.wait(timeout=5.0)

    if mutation == "delete_db":
        manager.delete_db("sales")
    elif mutation == "edit_db":
        manager.edit_db(
            DBConfig(
                db_type="sqlite",
                db_name="sales",
                file_path=env["db_b"],
                comment="edited mid-build",
            )
        )
    else:
        manager.invalidate_connector("sales")

    release_build.set()
    thread.join(timeout=5.0)
    assert not errors
    assert len(results) == 1
    assert "sales" not in manager._connector_cache

    if mutation == "delete_db":
        with pytest.raises(Exception):
            manager.get_connector("sales")
    elif mutation == "edit_db":
        assert _read_marker(manager.get_connector("sales")) == "MARKER_B"
    else:
        rebuilt = manager.get_connector("sales")
        assert rebuilt is not results[0]


@pytest.mark.parametrize("operation", ["delete_db", "edit_db", "add_db"])
def test_legacy_mutations_dispose_off_event_loop(env, monkeypatch, operation):
    manager: ConnectorManager = env["manager"]
    env["dao"].add_file_db("sales", "sqlite", env["db_a"])
    cached = manager.get_connector("sales")

    disposed_event = threading.Event()
    dispose_threads = []
    original_dispose = cached._engine.dispose

    def tracking_dispose():
        dispose_threads.append(threading.get_ident())
        try:
            original_dispose()
        finally:
            disposed_event.set()

    monkeypatch.setattr(cached._engine, "dispose", tracking_dispose)

    async def run_in_loop() -> int:
        loop_thread = threading.get_ident()
        if operation == "delete_db":
            manager.delete_db("sales")
        elif operation == "edit_db":
            manager.edit_db(
                DBConfig(
                    db_type="sqlite",
                    db_name="sales",
                    file_path=env["db_b"],
                    comment="edited",
                )
            )
        else:
            env["dao"].delete_db("sales")
            manager.add_db(
                DBConfig(
                    db_type="sqlite",
                    db_name="sales",
                    file_path=env["db_b"],
                    comment="re-added",
                )
            )
        assert "sales" not in manager._connector_cache
        return loop_thread

    loop_thread = asyncio.run(run_in_loop())
    assert disposed_event.wait(timeout=5.0)
    assert dispose_threads == [dispose_threads[0]]
    assert dispose_threads[0] != loop_thread

    if operation in ("edit_db", "add_db"):
        assert _read_marker(manager.get_connector("sales")) == "MARKER_B"


def test_async_refresh_invalidates_off_event_loop_before_embedding(env, monkeypatch):
    manager: ConnectorManager = env["manager"]
    env["dao"].add_file_db("sales", "sqlite", env["db_a"])
    cached = manager.get_connector("sales")

    order = []
    dispose_threads = []
    embed_done = threading.Event()
    original_dispose = cached._engine.dispose

    def tracking_dispose():
        dispose_threads.append(threading.get_ident())
        order.append("dispose")
        original_dispose()

    def tracking_embed(db_name, db_type):
        order.append(f"embed:{db_name}:{db_type}")
        embed_done.set()

    monkeypatch.setattr(cached._engine, "dispose", tracking_dispose)
    manager._db_summary_client.db_summary_embedding.side_effect = tracking_embed

    async def run_refresh() -> int:
        loop_thread = threading.get_ident()
        await manager.async_db_summary_embedding("sales", "sqlite")
        assert "sales" not in manager._connector_cache
        return loop_thread

    loop_thread = asyncio.run(run_refresh())
    assert embed_done.wait(timeout=5.0)
    assert dispose_threads
    assert dispose_threads[0] != loop_thread
    assert order == ["dispose", "embed:sales:sqlite"]
