"""HydraDB graph store integration tests.

Skipped unless ``HYDRADB_HOST`` is set. Truncation also needs
``HYDRADB_ALLOW_TRUNCATE=true`` and uses the knowledge-space name
``hydradb_store_itest``, which maps to its own HydraDB tenant. Do not point
these tests at a graph that holds application data.

The fixture expects a node started the way the HydraDB README starts one
(Bolt on that host, token in ``HYDRADB_TOKEN`` or ``HYDRADB_PASSWORD``).
"""

import asyncio
import os

import pytest

from dbgpt.storage.graph_store.graph import Direction, Edge, MemoryGraph, Vertex
from dbgpt_ext.storage.graph_store.hydradb_store import (
    HydraDBStore,
    HydraDBStoreConfig,
)
from dbgpt_ext.storage.knowledge_graph.community.hydradb_store_adapter import (
    HydraDBStoreAdapter,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("HYDRADB_HOST"),
    reason="HYDRADB_HOST is not set",
)

_TEST_SPACE = "hydradb_store_itest"


def _config() -> HydraDBStoreConfig:
    config = HydraDBStoreConfig(
        host=os.environ["HYDRADB_HOST"],
        port=int(os.environ.get("HYDRADB_PORT", "7687")),
        username=os.environ.get("HYDRADB_USER", "hydradb"),
        password=os.environ.get("HYDRADB_TOKEN")
        or os.environ.get("HYDRADB_PASSWORD", ""),
        database=os.environ.get("HYDRADB_DATABASE", "default"),
        enable_summary=False,
        enable_similarity_search=False,
    )
    config.name = _TEST_SPACE
    return config


@pytest.fixture
def adapter():
    if os.getenv("HYDRADB_ALLOW_TRUNCATE", "").lower() != "true":
        pytest.skip("HYDRADB_ALLOW_TRUNCATE=true is required before truncation")
    store = HydraDBStore(_config())
    graph_adapter = HydraDBStoreAdapter(store)
    graph_adapter.truncate()
    yield graph_adapter
    graph_adapter.truncate()
    store.conn.close()


def _sample_graph() -> MemoryGraph:
    graph = MemoryGraph()
    graph.upsert_vertex(Vertex("Report", "Report", vertex_type="document", content=""))
    graph.upsert_vertex(
        Vertex(
            "c1",
            "c1",
            vertex_type="chunk",
            content="Alice knows Bob in Paris",
        )
    )
    graph.upsert_vertex(
        Vertex("c2", "c2", vertex_type="chunk", content="Bob likes Cara")
    )
    for name in ("Alice", "Bob", "Cara"):
        graph.upsert_vertex(Vertex(name, name, vertex_type="entity", description=name))
    graph.append_edge(
        Edge("Report", "c1", "include", edge_type="document_include_chunk")
    )
    graph.append_edge(
        Edge("Report", "c2", "include", edge_type="document_include_chunk")
    )
    graph.append_edge(
        Edge(
            "c1",
            "Alice",
            "include",
            edge_type="chunk_include_entity",
            _chunk_id="c1",
        )
    )
    graph.append_edge(
        Edge(
            "c1",
            "Bob",
            "include",
            edge_type="chunk_include_entity",
            _chunk_id="c1",
        )
    )
    graph.append_edge(
        Edge(
            "c2",
            "Bob",
            "include",
            edge_type="chunk_include_entity",
            _chunk_id="c2",
        )
    )
    graph.append_edge(
        Edge(
            "c2",
            "Cara",
            "include",
            edge_type="chunk_include_entity",
            _chunk_id="c2",
        )
    )
    graph.append_edge(Edge("c1", "c2", "next", edge_type="chunk_next_chunk"))
    graph.append_edge(
        Edge(
            "Alice",
            "Bob",
            "knows",
            edge_type="relation",
            description="friends",
            _chunk_id="c1",
        )
    )
    graph.append_edge(
        Edge(
            "Bob",
            "Cara",
            "likes",
            edge_type="relation",
            description="likes",
            _chunk_id="c2",
        )
    )
    return graph


def _vids(graph) -> set:
    return {vertex.vid for vertex in graph.vertices()}


def test_insert_triplet_twice_is_one_edge(adapter: HydraDBStoreAdapter):
    adapter.insert_triplet("A", "0", "B")
    adapter.insert_triplet("A", "0", "B")
    adapter.insert_triplet("A", "1", "B")
    triplets = adapter.get_triplets("A")
    assert sorted(triplets) == [("0", "B"), ("1", "B")]


def test_document_graph_round_trip(adapter: HydraDBStoreAdapter):
    graph = _sample_graph()
    adapter.upsert_graph(graph)
    first = adapter.get_full_graph(limit=100)
    adapter.upsert_graph(graph)
    second = adapter.get_full_graph(limit=100)
    assert _vids(first) == _vids(second)
    assert first.edge_count == second.edge_count
    assert _vids(second) == {"Report", "c1", "c2", "Alice", "Bob", "Cara"}
    assert second.edge_count == 9

    assert adapter.get_triplets("Alice") == [("knows", "Bob")]
    assert adapter.get_triplets("Bob") == [("likes", "Cara")]
    document = adapter.get_document_vertex("Report")
    assert document is not None
    assert document.vid == "Report"

    out1 = adapter.explore_trigraph(["Alice"], direct=Direction.OUT, depth=1, limit=20)
    assert "Bob" in _vids(out1)
    assert "Cara" not in _vids(out1)

    out2 = adapter.explore_trigraph(["Alice"], direct=Direction.OUT, depth=2, limit=20)
    assert {"Alice", "Bob", "Cara"} <= _vids(out2)

    out3 = adapter.explore_trigraph(["Alice"], direct=Direction.OUT, depth=3, limit=20)
    assert "Cara" in _vids(out3)

    incoming = adapter.explore_trigraph(["Bob"], direct=Direction.IN, depth=1, limit=20)
    assert "Alice" in _vids(incoming)
    assert "Cara" not in _vids(incoming)

    both = adapter.explore_trigraph(["Bob"], direct=Direction.BOTH, depth=1, limit=20)
    assert {"Alice", "Bob", "Cara"} <= _vids(both)

    docgraph = adapter.explore_docgraph_with_entities(["Alice"], limit=20)
    assert {"Report", "c1", "Alice"} <= _vids(docgraph)

    keyword = adapter.explore_docgraph_without_entities(["Paris"], limit=20)
    assert "c1" in _vids(keyword)
    assert "Report" in _vids(keyword)
    assert "c2" not in _vids(keyword)
    missed = adapter.explore_docgraph_without_entities(["paris"], limit=20)
    assert "c1" not in _vids(missed)

    adapter.delete_document("c1")
    after = adapter.get_full_graph(limit=100)
    assert "c1" not in _vids(after)
    assert adapter.get_triplets("Alice") == []
    assert adapter.get_triplets("Bob") == [("likes", "Cara")]
    assert "Paris" not in "".join(
        vertex.get_prop("content") or ""
        for vertex in adapter.explore_docgraph_without_entities(
            ["Paris"], limit=20
        ).vertices()
    )

    adapter.truncate()
    assert adapter.get_full_graph(limit=100).vertex_count == 0


def test_discover_communities(adapter: HydraDBStoreAdapter):
    adapter.upsert_entities(
        iter(
            [
                Vertex("Alice", "Alice", _community_id="c1"),
                Vertex("Bob", "Bob", _community_id="c1"),
                Vertex("Cara", "Cara", _community_id="c2"),
            ]
        )
    )
    found = asyncio.run(adapter.discover_communities())
    assert set(found) == {"c1", "c2"}
