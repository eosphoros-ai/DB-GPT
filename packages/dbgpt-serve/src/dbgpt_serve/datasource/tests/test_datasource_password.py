"""Regression tests for the datasource password round trip."""

from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from dbgpt.storage.metadata.db_manager import DatabaseManager
from dbgpt_ext.datasource.rdbms.conn_maxcompute import MaxComputeConnector
from dbgpt_ext.datasource.rdbms.conn_mysql import MySQLConnector
from dbgpt_serve.datasource.api.schemas import DatasourceCreateRequest
from dbgpt_serve.datasource.config import ServeConfig
from dbgpt_serve.datasource.manages import ConnectorManager
from dbgpt_serve.datasource.manages.connect_config_db import (
    ConnectConfigDao,
    ConnectConfigEntity,
)
from dbgpt_serve.datasource.manages.db_conn_info import DBConfig
from dbgpt_serve.datasource.service.service import Service


@pytest.fixture()
def service(tmp_path, monkeypatch):
    dbm = DatabaseManager()
    dbm.init_db(f"sqlite:///{tmp_path}/meta.db")
    ConnectConfigEntity.__table__.create(dbm.engine)
    dao = ConnectConfigDao(db_manager=dbm)
    dao.add_url_db("sales", "mysql", "db.local", 3306, "reader", "original")
    manager = ConnectorManager(None)
    manager.storage = dao
    monkeypatch.setattr(
        manager,
        "_supported_types",
        lambda: {"mysql": MySQLConnector, "maxcompute": MaxComputeConnector},
    )
    monkeypatch.setattr(manager, "create_connector", Mock())
    monkeypatch.setattr(Service, "datasource_manager", property(lambda _: manager))
    return Service(None, ServeConfig(), dao)


def test_list_test_edit_preserves_password(service):
    source = service.get_list()[0]
    assert source.params["password"] == "******"
    assert service.get(source.id).params == source.params
    source.params["port"] = "3306"
    source.description = "Updated sales"
    source.params["pool_size"] = 7
    assert service.test_connection(source)
    manager = service.datasource_manager
    assert manager.create_connector.call_args.args[0].password == "original"
    assert source.params["password"] == "******"
    updated = service.update(source)
    assert updated.params["password"] == "******"
    assert updated.params["pool_size"] == 7
    config = service.dao.get_db_config("sales")
    assert config["db_pwd"] == "original"
    assert config["comment"] == "Updated sales"


def test_update_rejects_renaming_database(service):
    source = service.get_list()[0]
    source.params["database"] = "renamed"
    with pytest.raises(HTTPException) as error:
        service.update(source)
    assert error.value.status_code == 400
    assert "cannot be changed" in error.value.detail
    assert service.dao.get_db_config("sales")["db_name"] == "sales"
    assert service.dao.get_by_names("renamed") is None


def test_new_password_allows_change_of_target(service):
    source = service.get_list()[0]
    source.params.update(host="new.local", password="new-password")
    assert service.test_connection(source)
    service.update(source)
    config = service.dao.get_db_config("sales")
    assert config["db_host"] == "new.local"
    assert config["db_pwd"] == "new-password"


def test_connection_revision_tracks_password_but_not_description(service):
    before = service.get_connection_revisions()["sales"]
    source = service.get_list()[0]
    source.description = "Updated sales"
    service.update(source)
    assert service.get_connection_revisions()["sales"] == before

    source.params["password"] = "replacement"
    service.update(source)
    assert service.get_list()[0].params["password"] == "******"
    assert service.get_connection_revisions()["sales"] != before


@pytest.mark.parametrize("password", ["replacement", "", "******"])
def test_explicit_password_change(service, password):
    source = service.get_list()[0]
    request = DatasourceCreateRequest(
        id=source.id,
        type=source.type,
        params={**source.params, "password": password},
        password_changed=True,
    )
    assert service.test_connection(request)
    create = service.datasource_manager.create_connector
    assert create.call_args.args[0].password == password
    response = service.update(request)
    assert response.params["password"] == ("******" if password else "")
    assert service.dao.get_db_config("sales")["db_pwd"] == password


def test_preserves_environment_reference(service, monkeypatch):
    monkeypatch.setenv("DB_TEST_PASSWORD", "resolved")
    source = service.get_list()[0]
    reference = "${env:DB_TEST_PASSWORD}"
    source.params["password"] = reference
    assert service.test_connection(source)
    masked = service.update(source)
    assert masked.params["password"] == "******"
    assert service.test_connection(masked)
    create = service.datasource_manager.create_connector
    assert create.call_args.args[0].password == "resolved"
    service.update(masked)
    assert service.dao.get_db_config("sales")["db_pwd"] == reference


@pytest.mark.parametrize(
    "changes",
    [{"host": "other.local"}, {"user": "other"}, {"port": 3307}, {"driver": "other"}],
)
def test_mask_cannot_redirect_saved_password(service, changes):
    source = service.get_list()[0]
    source.params.update(changes)
    with pytest.raises(ValueError, match="password"):
        service.test_connection(source)
    service.datasource_manager.create_connector.assert_not_called()
    with pytest.raises(ValueError, match="password"):
        service.update(source)
    assert service.dao.get_db_config("sales")["db_pwd"] == "original"


def test_maxcompute_access_key(service):
    service.dao.add_url_db("warehouse", "maxcompute", "endpoint", 0, "user", "key")
    source = service.get_list("maxcompute")[0]
    assert source.params["access_key"] == "******"
    assert service.test_connection(source)
    create = service.datasource_manager.create_connector
    assert create.call_args.args[0].access_key == "key"
    service.update(source)
    assert service.dao.get_db_config("warehouse")["db_pwd"] == "key"


def test_does_not_store_mask_on_create_or_copy_between_ids(service):
    source = service.get_list()[0]
    source.id += 1
    for operation in (service.create, service.test_connection, service.update):
        with pytest.raises(ValueError, match="password"):
            operation(source)
    service.datasource_manager.create_connector.assert_not_called()
    assert service.dao.get_db_config("sales")["db_pwd"] == "original"


def test_driver_error_does_not_reveal_reused_password(service):
    source = service.get_list()[0]
    service.datasource_manager.create_connector.side_effect = ValueError("original")
    with pytest.raises(ValueError) as error:
        service.test_connection(source)
    assert "original" not in str(error.value)


def test_legacy_test_and_edit(service, monkeypatch):
    manager = service.datasource_manager
    connector = Mock()
    monkeypatch.setattr(manager, "get_cls_by_dbtype", lambda _: connector)
    info = DBConfig(
        db_type="mysql",
        db_name="sales",
        db_host="db.local",
        db_port=3306,
        db_user="reader",
        db_pwd="******",
        comment="Edited",
    )
    manager.test_connect(info)
    assert connector.from_uri_db.call_args.kwargs["pwd"] == "original"
    manager.edit_db(info)
    assert service.dao.get_db_config("sales")["db_pwd"] == "original"
    assert info.db_pwd == "******"
    info.db_host = "other.local"
    with pytest.raises(ValueError, match="password"):
        manager.test_connect(info)
    with pytest.raises(ValueError, match="password"):
        manager.edit_db(info)
