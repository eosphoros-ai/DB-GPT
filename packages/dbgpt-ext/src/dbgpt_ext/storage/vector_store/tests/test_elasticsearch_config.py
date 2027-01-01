"""Tests for Elasticsearch connection settings of ElasticDocumentStore."""

import sys
import types
from unittest.mock import MagicMock

import pytest

from dbgpt_ext.storage.full_text.elasticsearch import ElasticDocumentStore
from dbgpt_ext.storage.vector_store.elastic_store import ElasticsearchStoreConfig

_ENV_KEYS = (
    "ELASTICSEARCH_URL",
    "ELASTICSEARCH_PORT",
    "ELASTICSEARCH_USER",
    "ELASTICSEARCH_USERNAME",
    "ELASTICSEARCH_PASSWORD",
)


def _create_store(monkeypatch, env=None, **config_kwargs):
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in (env or {}).items():
        monkeypatch.setenv(key, value)

    fake_client = MagicMock()
    fake_client.indices.exists.return_value = True
    elasticsearch_cls = MagicMock(return_value=fake_client)
    fake_module = types.ModuleType("elasticsearch")
    fake_module.Elasticsearch = elasticsearch_cls
    monkeypatch.setitem(sys.modules, "elasticsearch", fake_module)

    config = ElasticsearchStoreConfig(**config_kwargs)
    ElasticDocumentStore(config, name="test-index")
    return elasticsearch_cls


def test_env_overrides_dataclass_defaults(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={
            "ELASTICSEARCH_URL": "10.1.2.3",
            "ELASTICSEARCH_PORT": "9300",
            "ELASTICSEARCH_USERNAME": "myuser",
            "ELASTICSEARCH_PASSWORD": "secret",
        },
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["http://10.1.2.3:9300"],
        basic_auth=("myuser", "secret"),
    )


def test_config_used_when_env_is_absent(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        uri="es.example.com",
        port="9333",
        user="es-user",
        password="es-password",
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["http://es.example.com:9333"],
        basic_auth=("es-user", "es-password"),
    )


def test_https_scheme_in_uri_is_preserved(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={
            "ELASTICSEARCH_URL": "https://es.example.com",
            "ELASTICSEARCH_PORT": "9443",
        },
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["https://es.example.com:9443"],
        basic_auth=("elastic", "dbgpt"),
    )


def test_uri_with_port_is_not_duplicated(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={"ELASTICSEARCH_URL": "https://es.example.com:9443"},
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["https://es.example.com:9443"],
        basic_auth=("elastic", "dbgpt"),
    )


def test_legacy_elasticsearch_user_env_is_supported(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={
            "ELASTICSEARCH_URL": "10.1.2.3",
            "ELASTICSEARCH_USER": "legacy-user",
            "ELASTICSEARCH_PASSWORD": "legacy-password",
        },
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["http://10.1.2.3:9200"],
        basic_auth=("legacy-user", "legacy-password"),
    )


def test_ipv6_uri_gets_configured_port(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={
            "ELASTICSEARCH_URL": "http://[::1]",
            "ELASTICSEARCH_PORT": "9200",
        },
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["http://[::1]:9200"],
        basic_auth=("elastic", "dbgpt"),
    )


def test_path_prefix_uri_gets_port_before_path(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={
            "ELASTICSEARCH_URL": "https://es.example.com/proxy",
            "ELASTICSEARCH_PORT": "9443",
        },
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["https://es.example.com:9443/proxy"],
        basic_auth=("elastic", "dbgpt"),
    )


def test_scheme_less_uri_with_port_is_not_duplicated(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={"ELASTICSEARCH_URL": "es.example.com:9443"},
    )

    elasticsearch_cls.assert_called_once_with(
        hosts=["http://es.example.com:9443"],
        basic_auth=("elastic", "dbgpt"),
    )


def test_empty_credentials_disable_basic_auth(monkeypatch):
    elasticsearch_cls = _create_store(
        monkeypatch,
        env={
            "ELASTICSEARCH_USERNAME": "",
            "ELASTICSEARCH_PASSWORD": "",
        },
    )

    elasticsearch_cls.assert_called_once_with(hosts=["http://localhost:9200"])


@pytest.mark.parametrize("bad_port", ["65536", "not-a-port"])
def test_invalid_explicit_port_raises_instead_of_falling_back(monkeypatch, bad_port):
    with pytest.raises(ValueError):
        _create_store(
            monkeypatch,
            env={"ELASTICSEARCH_URL": f"https://es.example.com:{bad_port}"},
        )
