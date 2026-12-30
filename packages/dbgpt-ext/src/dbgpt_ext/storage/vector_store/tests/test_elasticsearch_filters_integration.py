"""Integration tests for metadata filters on the Elasticsearch stores.

Requires a running Elasticsearch, e.g.::

    docker run -d -p 9200:9200 -e discovery.type=single-node \\
        -e xpack.security.enabled=false \\
        docker.elastic.co/elasticsearch/elasticsearch:8.19.7

``ELASTICSEARCH_TEST_HOST`` / ``ELASTICSEARCH_TEST_PORT`` select another server.
The module is skipped when none is reachable.
"""

import hashlib
import os
import time
import uuid

import pytest

pytest.importorskip("elasticsearch")
pytest.importorskip("langchain")

from dbgpt.core import Chunk, Embeddings  # noqa: E402
from dbgpt.storage.vector_store.filters import (  # noqa: E402
    FilterCondition,
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)

ES_HOST = os.environ.get("ELASTICSEARCH_TEST_HOST", "localhost")
ES_PORT = os.environ.get("ELASTICSEARCH_TEST_PORT", "9200")


def _elasticsearch_available() -> bool:
    try:
        from elasticsearch import Elasticsearch

        return bool(Elasticsearch(f"http://{ES_HOST}:{ES_PORT}").ping())
    except Exception:
        return False


if not _elasticsearch_available():
    pytest.skip("Elasticsearch not available", allow_module_level=True)

from dbgpt_ext.storage.full_text.elasticsearch import (  # noqa: E402
    ElasticDocumentStore,
)
from dbgpt_ext.storage.vector_store.elastic_store import (  # noqa: E402
    ElasticsearchStoreConfig,
    ElasticStore,
)


class _HashEmbeddings(Embeddings):
    def _vec(self, text):
        digest = hashlib.sha256(text.encode()).digest()
        return [0.1 + b / 255 for b in digest[:8]]

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)

    async def aembed_documents(self, texts):
        return self.embed_documents(texts)

    async def aembed_query(self, text):
        return self.embed_query(text)


# Like the table and field chunks DBSchemaRetriever filters on: names with
# capitals, underscores and spaces, and an int flag; plus a date-like string,
# which dynamic mapping maps as a date
TABLES = ["Orders", "order_items", "Users Table", "users"]
CHUNKS = [
    Chunk(
        content=f"field chunk {i} of {table}",
        metadata={
            "table_name": table,
            "n": i,
            "day": f"2026-12-0{i + 1}",
            "idx": f"{table}-{i}",
        },
    )
    for table in TABLES
    for i in range(3)
]

CASES = {
    "eq-capital": (
        [MetadataFilter(key="table_name", value="Orders")],
        lambda m: m["table_name"] == "Orders",
    ),
    "eq-space": (
        [MetadataFilter(key="table_name", value="Users Table")],
        lambda m: m["table_name"] == "Users Table",
    ),
    "eq-token-of-another-value": (
        [MetadataFilter(key="table_name", value="users")],
        lambda m: m["table_name"] == "users",
    ),
    "in": (
        [
            MetadataFilter(
                key="table_name",
                operator=FilterOperator.IN,
                value=["order_items", "Orders"],
            )
        ],
        lambda m: m["table_name"] in ("order_items", "Orders"),
    ),
    "ne": (
        [MetadataFilter(key="table_name", operator=FilterOperator.NE, value="Orders")],
        lambda m: m["table_name"] != "Orders",
    ),
    "gt": (
        [MetadataFilter(key="n", operator=FilterOperator.GT, value=1)],
        lambda m: m["n"] > 1,
    ),
    "nin": (
        [MetadataFilter(key="n", operator=FilterOperator.NIN, value=[0])],
        lambda m: m["n"] != 0,
    ),
    "and": (
        [
            MetadataFilter(key="table_name", value="Orders"),
            MetadataFilter(key="n", operator=FilterOperator.LTE, value=1),
        ],
        lambda m: m["table_name"] == "Orders" and m["n"] <= 1,
    ),
    "eq-date": (
        [MetadataFilter(key="day", value="2026-12-02")],
        lambda m: m["day"] == "2026-12-02",
    ),
    "ne-date": (
        [MetadataFilter(key="day", operator=FilterOperator.NE, value="2026-12-02")],
        lambda m: m["day"] != "2026-12-02",
    ),
}

# Variables the stores read before their config; they must not redirect the tests
_APPLICATION_VARIABLES = (
    "ELASTICSEARCH_URL",
    "ELASTICSEARCH_PORT",
    "ELASTICSEARCH_USER",
    "ELASTICSEARCH_USERNAME",
    "ELASTICSEARCH_PASSWORD",
)


@pytest.fixture(scope="module")
def isolated_environment():
    saved = {name: os.environ.pop(name, None) for name in _APPLICATION_VARIABLES}
    yield
    for name, value in saved.items():
        if value is not None:
            os.environ[name] = value


def _config():
    return ElasticsearchStoreConfig(uri=ES_HOST, port=ES_PORT, user="", password="")


@pytest.fixture(scope="module")
def vector_store(isolated_environment):
    store = ElasticStore(
        _config(),
        name=f"filters_{uuid.uuid4().hex[:8]}",
        embedding_fn=_HashEmbeddings(),
    )
    store.load_document(CHUNKS)
    store.es_client_python.indices.refresh(index=store.index_name)
    yield store
    store.delete_vector_name(store.index_name)


@pytest.fixture(scope="module")
def full_text_store(isolated_environment):
    store = ElasticDocumentStore(_config(), name=f"filters_{uuid.uuid4().hex[:8]}")
    store.load_document(CHUNKS)
    deadline = time.time() + 10
    while time.time() < deadline and len(_full_text_search(store, None)) < len(CHUNKS):
        time.sleep(0.2)
    yield store
    store.delete_vector_name(store._index_name)


def _vector_search(store, filters):
    return store.similar_search_with_scores("chunk", 100, 0.0, filters)


def _full_text_search(store, filters):
    return store.similar_search_with_scores("chunk", 100, 0.0, filters)


def _expected(predicate):
    return sorted(c.metadata["idx"] for c in CHUNKS if predicate(c.metadata))


def test_vector_store_reads_the_port_from_its_config(vector_store):
    assert vector_store.port == ES_PORT


def test_vector_store_keeps_the_chunk_ids(isolated_environment):
    # delete_by_ids() is called with the ids load_document() returns
    store = ElasticStore(
        _config(),
        name=f"ids_{uuid.uuid4().hex[:8]}",
        embedding_fn=_HashEmbeddings(),
    )
    try:
        chunks = [Chunk(content=f"chunk {i}", metadata={"i": i}) for i in range(3)]
        ids = store.load_document(chunks)
        client = store.es_client_python
        client.indices.refresh(index=store.index_name)
        hits = client.search(index=store.index_name, query={"match_all": {}})
        assert sorted(h["_id"] for h in hits["hits"]["hits"]) == sorted(
            c.chunk_id for c in chunks
        )
        assert sorted(ids) == sorted(c.chunk_id for c in chunks)

        store.delete_by_ids(",".join(ids))
        client.indices.refresh(index=store.index_name)
        assert client.count(index=store.index_name)["count"] == 0
    finally:
        store.delete_vector_name(store.index_name)


@pytest.mark.parametrize("case", CASES, ids=CASES)
def test_vector_store_applies_metadata_filters(vector_store, case):
    filters, predicate = CASES[case]
    found = _vector_search(vector_store, MetadataFilters(filters=filters))
    assert sorted(c.metadata["idx"] for c in found) == _expected(predicate)


def test_vector_store_or_condition(vector_store):
    filters = MetadataFilters(
        condition=FilterCondition.OR,
        filters=[
            MetadataFilter(key="table_name", value="Orders"),
            MetadataFilter(key="table_name", value="users"),
        ],
    )
    found = _vector_search(vector_store, filters)
    assert sorted(c.metadata["idx"] for c in found) == _expected(
        lambda m: m["table_name"] in ("Orders", "users")
    )


@pytest.mark.parametrize("case", CASES, ids=CASES)
def test_full_text_store_applies_metadata_filters(full_text_store, case):
    filters, predicate = CASES[case]
    found = _full_text_search(full_text_store, MetadataFilters(filters=filters))
    assert sorted(c.metadata["idx"] for c in found) == _expected(predicate)
