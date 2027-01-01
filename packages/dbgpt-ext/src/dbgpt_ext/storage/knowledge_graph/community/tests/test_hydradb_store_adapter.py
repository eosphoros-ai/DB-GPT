"""Unit tests for HydraDBStoreAdapter. The driver is not opened."""

import asyncio
import json

import pytest

from dbgpt.core import Chunk
from dbgpt.storage.graph_store.graph import Direction, Edge, Vertex
from dbgpt.storage.knowledge_graph.base import ParagraphChunk
from dbgpt_ext.storage.graph_store.hydradb_store import (
    HydraDBStore,
    HydraDBStoreConfig,
    vertex_key,
)
from dbgpt_ext.storage.knowledge_graph.community.hydradb_store_adapter import (
    _BATCH_SIZE,
    HydraDBStoreAdapter,
)


class _Conn:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = list(responses or [])
        self._closed = False

    def run(self, query, **params):
        self.calls.append((query, params))
        if self.responses:
            return self.responses.pop(0)
        return []


class _Rec(dict):
    """Enough of a Bolt record for the adapter."""


class _Node:
    def __init__(self, vid, label="entity", **props):
        self.labels = frozenset({label})
        self.element_id = "1"
        self._props = {"vid": vid, "name": props.pop("name", vid), **props}

    def items(self):
        return self._props.items()


class _Rel:
    def __init__(self, start, end, name, rel_type="relation"):
        self.type = rel_type
        self.start_node = start
        self.end_node = end
        self._props = {"name": name, "description": "d", "_chunk_id": "c1"}

    def items(self):
        return self._props.items()


class _Path:
    def __init__(self, nodes, rels):
        self.nodes = tuple(nodes)
        self.relationships = tuple(rels)


def _adapter(conn=None):
    conn = conn or _Conn()
    store = HydraDBStore(HydraDBStoreConfig(password="t"), connector=conn)
    return HydraDBStoreAdapter(store), conn


def test_entity_upsert_is_batched_unwind_without_map_set():
    adapter, conn = _adapter()
    entities = [Vertex(vid=str(i), name=str(i)) for i in range(_BATCH_SIZE + 1)]
    adapter.upsert_entities(iter(entities))
    assert len(conn.calls) == 2
    first, second = conn.calls
    assert len(first[1]["rows"]) == _BATCH_SIZE
    assert len(second[1]["rows"]) == 1
    query = first[0]
    assert "UNWIND $rows AS row" in query
    assert "MERGE (n {id: row.id})" in query
    assert "SET n:entity" in query
    assert "n.vid = row.vid" in query
    assert "+=" not in query
    row = first[1]["rows"][0]
    assert row["id"] == vertex_key("entity", "0")
    assert row["vid"] == "0"
    assert 0 <= row["id"] < 2**63


def test_empty_upsert_does_not_query():
    adapter, conn = _adapter()
    adapter.upsert_entities(iter([]))
    adapter.upsert_chunks(iter([]))
    assert conn.calls == []


def test_edge_upsert_uses_integer_ids_and_explicit_set():
    adapter, conn = _adapter()
    adapter.upsert_edge(
        iter([Edge("Alice", "Bob", "knows", description="friends", _chunk_id="c1")]),
        "relation",
        "entity",
        "entity",
    )
    query, params = conn.calls[0]
    assert "MERGE (src)-[r:relation {id: row.eid}]->(dst)" in query
    assert "SET r.name = row.name" in query
    assert "CONTAINS" not in query
    row = params["rows"][0]
    assert row["sid"] == vertex_key("entity", "Alice")
    assert row["tid"] == vertex_key("entity", "Bob")
    assert row["name"] == "knows"
    assert row["chunk_id"] == "c1"
    assert isinstance(row["eid"], int)


def test_invalid_label_is_rejected():
    adapter, _conn = _adapter()
    with pytest.raises(ValueError, match="relationship type"):
        adapter.upsert_edge(iter([Edge("a", "b", "r")]), "rel type", "entity", "entity")


def test_keyword_search_filters_in_python_and_does_not_use_contains():
    chunks = [
        _Rec(
            {
                "vid": "c1",
                "name": "c1",
                "content": "Alice knows Bob in Paris",
            }
        ),
        _Rec({"vid": "c2", "name": "c2", "content": "other text"}),
    ]
    doc_link = [_Rec({"dvid": "doc", "dname": "Report"})]
    adapter, conn = _adapter(_Conn(responses=[chunks, doc_link]))
    graph = adapter.explore_docgraph_without_entities(["Paris", "nope"])
    assert graph.has_vertex("c1")
    assert graph.has_vertex("doc")
    assert not graph.has_vertex("c2")
    assert graph.edge_count == 1
    scan_query = conn.calls[0][0]
    assert "CONTAINS" not in scan_query
    assert "c.content" in scan_query
    # Document link is resolved from the matched chunk id, not a global scan.
    assert "c:chunk {id: $id}" in conn.calls[1][0]
    # Same rows, lowercase keyword: the check is case-sensitive.
    again, _conn2 = _adapter(_Conn(responses=[chunks, doc_link]))
    missed = again.explore_docgraph_without_entities(["paris"])
    assert not missed.has_vertex("c1")


def test_discover_communities_drops_nulls_and_duplicates():
    rows = [
        _Rec({"community_id": "c1"}),
        _Rec({"community_id": None}),
        _Rec({"community_id": "c1"}),
        _Rec({"community_id": "c2"}),
    ]
    adapter, conn = _adapter(_Conn(responses=[rows]))
    found = asyncio.run(adapter.discover_communities())
    assert found == ["c1", "c2"]
    query = conn.calls[0][0]
    assert "DISTINCT" in query
    assert "IS NULL" not in query
    assert "IN " not in query


def test_explore_direction_and_skips_vectors():
    alice = _Node("Alice")
    bob = _Node("Bob")
    path = _Path([alice, bob], [_Rel(alice, bob, "knows")])
    adapter, conn = _adapter(_Conn(responses=[[_Rec({"path": path})]]))
    graph = adapter.explore_trigraph(
        ["Alice", [0.1, 0.2]],
        direct=Direction.OUT,
        depth=2,
        limit=10,
    )
    assert len(conn.calls) == 1
    _query, params = conn.calls[0]
    assert params["direction"] == "outgoing"
    assert params["depth"] == 2
    assert params["path_count"] == 10
    assert params["source"] == vertex_key("entity", "Alice")
    assert "algo.SSpaths" in conn.calls[0][0]
    assert "relTypes: ['relation']" in conn.calls[0][0]
    assert graph.has_vertex("Alice")
    assert graph.has_vertex("Bob")
    assert graph.edge_count == 1

    adapter, conn = _adapter()
    both = adapter.explore_trigraph(["Bob"], direct=Direction.BOTH, depth=1)
    assert both.vertex_count == 0
    assert conn.calls[0][1]["direction"] == "both"
    incoming = adapter.explore_trigraph(["Bob"], direct=Direction.IN, depth=0)
    assert incoming.vertex_count == 0
    assert conn.calls[1][1]["direction"] == "incoming"
    assert conn.calls[1][1]["depth"] == 3


def test_schema_is_static_and_labels_are_unchecked():
    adapter, conn = _adapter()
    schema = json.loads(adapter.get_schema())
    assert schema["node_labels"] == ["document", "chunk", "entity"]
    assert schema["relationship_types"] == ["relation", "include", "next"]
    from dbgpt.storage.graph_store.graph import GraphElemType

    assert adapter.check_label(GraphElemType.ENTITY) is True
    adapter.create_graph_label(GraphElemType.ENTITY, [])
    assert conn.calls == []


def test_delete_document_uses_unwind_not_in():
    adapter, conn = _adapter()
    adapter.delete_document("c1, c2")
    queries = [query for query, _params in conn.calls]
    assert any(
        "DETACH DELETE" in query and "UNWIND $rows AS row" in query for query in queries
    )
    assert any("_chunk_id: row.chunk_id" in query for query in queries)
    assert all(" IN " not in query for query in queries)
    assert all("CONTAINS" not in query for query in queries)


def test_query_collects_a_path_and_swallows_server_errors():
    alice = _Node("Alice", description="a")
    bob = _Node("Bob")
    path = _Path([alice, bob], [_Rel(alice, bob, "knows")])
    adapter, _conn = _adapter(_Conn(responses=[[_Rec({"path": path})]]))
    graph = adapter.query("CALL algo.SSpaths(...) YIELD path RETURN path")
    assert graph.has_vertex("Alice")
    edge = next(iter(graph.edges()))
    assert edge.sid == "Alice"
    assert edge.tid == "Bob"
    assert edge.name == "knows"

    class _Boom:
        def run(self, query, **params):
            raise RuntimeError("rejected")

    adapter, _conn = _adapter(_Boom())
    assert adapter.query("RETURN *").vertex_count == 0


def test_doc_include_chunk_writes_parent_id():
    adapter, conn = _adapter()
    chunk = ParagraphChunk(
        chunk_id="c1",
        chunk_name="c1",
        content="hello",
        chunk_parent_id="doc-1",
        chunk_parent_name="Report",
        parent_is_document=True,
    )
    adapter.upsert_doc_include_chunk(chunk)
    joined = "\n".join(query for query, _params in conn.calls)
    assert "SET n:document" in joined
    assert "SET n:chunk" in joined
    assert "MERGE (src)-[r:include {id: row.eid}]->(dst)" in joined
    edge_call = conn.calls[-1]
    row = edge_call[1]["rows"][0]
    assert row["sid"] == vertex_key("document", "doc-1")
    assert row["tid"] == vertex_key("chunk", "c1")


def test_get_triplets_projects_name_not_type():
    adapter, conn = _adapter(_Conn(responses=[[_Rec({"rel": "knows", "obj": "Bob"})]]))
    assert adapter.get_triplets("Alice") == [("knows", "Bob")]
    query, params = conn.calls[0]
    assert "r.name AS rel" in query
    assert "type(r)" not in query
    assert params["id"] == vertex_key("entity", "Alice")


def test_stream_query_yields_one_graph():
    adapter, _conn = _adapter()

    async def collect():
        graphs = []
        async for graph in adapter.stream_query("MATCH (n:entity) RETURN n.vid AS vid"):
            graphs.append(graph)
        return graphs

    graphs = asyncio.run(collect())
    assert len(graphs) == 1


def test_base_chunk_upsert_uses_chunk_id():
    adapter, conn = _adapter()
    chunk = Chunk(chunk_id="leaf-1", chunk_name="leaf", content="Alice knows Bob")
    adapter.upsert_chunk_include_entity(chunk, Vertex("Alice", "Alice"))
    chunk_call = conn.calls[0]
    row = chunk_call[1]["rows"][0]
    assert row["vid"] == "leaf-1"
    assert row["content"] == "Alice knows Bob"
    assert row["id"] == vertex_key("chunk", "leaf-1")


def test_doc_include_chunk_does_not_clear_document_content():
    adapter, conn = _adapter()
    chunk = ParagraphChunk(
        chunk_id="c1",
        chunk_name="c1",
        content="hello",
        chunk_parent_id="doc-1",
        chunk_parent_name="Report",
        parent_is_document=True,
    )
    adapter.upsert_doc_include_chunk(chunk)
    document_query = conn.calls[0][0]
    assert "SET n:document" in document_query
    assert "n.content" not in document_query


def test_hierarchical_docgraph_walks_parent_chunks():
    entity_chunks = [
        _Rec(
            {
                "cvid": "leaf",
                "cname": "leaf",
                "content": "Alice knows Bob in Paris",
                "evid": "Alice",
                "ename": "Alice",
            }
        )
    ]
    no_direct_doc = []
    parent = [_Rec({"pvid": "parent", "pname": "H1", "content": "heading"})]
    doc_link = [_Rec({"dvid": "Report", "dname": "Report"})]
    adapter, _conn = _adapter(
        _Conn(responses=[entity_chunks, no_direct_doc, parent, doc_link])
    )
    graph = adapter.explore_docgraph_with_entities(["Alice"], limit=20)
    assert graph.has_vertex("Alice")
    assert graph.has_vertex("leaf")
    assert graph.has_vertex("parent")
    assert graph.has_vertex("Report")
    leaf = next(v for v in graph.vertices() if v.vid == "leaf")
    assert "Paris" in (leaf.get_prop("content") or "")


def test_get_full_graph_rejects_non_positive_limit():
    adapter, _conn = _adapter()
    with pytest.raises(ValueError, match="Limit"):
        adapter.get_full_graph(limit=0)
