"""HydraDB community store adapter.

Writes go through batched ``UNWIND`` statements. HydraDB rejects a lone
``CREATE``/``MERGE`` of a node and ``SET n += $map``. Reads that need whole
paths use ``CALL algo.SSpaths``. Reads that need properties project
``n.prop`` / ``r.prop`` and rebuild vertices client-side.

Keyword search still fetches chunk text with a bounded ``LIMIT`` and filters
in Python with a case-sensitive substring check. HydraDB 0.6.0 experimental
accepts ``CONTAINS``, but the scan keeps working if a node rejects it.
"""

import asyncio
import json
import logging
import re
import threading
from typing import (
    Any,
    AsyncGenerator,
    Dict,
    Iterable,
    Iterator,
    List,
    Optional,
    Sequence,
    Tuple,
    Union,
)

from dbgpt.core import Chunk
from dbgpt.storage.graph_store.graph import (
    Direction,
    Edge,
    Graph,
    GraphElemType,
    MemoryGraph,
    Vertex,
)
from dbgpt.storage.knowledge_graph.base import ParagraphChunk
from dbgpt_ext.storage.graph_store.hydradb_store import (
    HydraDBStore,
    edge_key,
    vertex_key,
)
from dbgpt_ext.storage.knowledge_graph.community.base import (
    Community,
    GraphStoreAdapter,
)

logger = logging.getLogger(__name__)

# Server admission control rejects a batch above 1024 rows.
_BATCH_SIZE = 1024
_MAX_QUERY_LIMIT = 1000
# Variable-length traversal has to be bounded. Depths above this are clamped.
_MAX_DEPTH = 15

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_DIRECTION = {
    Direction.OUT: "outgoing",
    Direction.IN: "incoming",
    Direction.BOTH: "both",
}


def _text(value: Any, default: str = "") -> str:
    """HydraDB ``SET`` values come from the row map. None is not a string."""
    if value is None:
        return default
    return str(value)


def _ident(value: str, what: str) -> str:
    """Reject labels that cannot be interpolated into a pattern."""
    if not value or not _IDENT.match(value):
        raise ValueError(
            f"Invalid HydraDB {what} {value!r}. Use a letter or underscore, "
            "then letters, digits, or underscores."
        )
    return value


def _batches(rows: Sequence[Dict[str, Any]], size: int = _BATCH_SIZE):
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


class HydraDBStoreAdapter(GraphStoreAdapter):
    """HydraDB community store adapter."""

    MAX_QUERY_LIMIT = _MAX_QUERY_LIMIT
    MAX_HIERARCHY_LEVEL = 3

    def __init__(self, graph_store: HydraDBStore) -> None:
        super().__init__(graph_store)
        # Serialize writes and deletes in this process so a degree check
        # cannot race with an include-edge write on the same vertex.
        self._write_lock = threading.RLock()
        self._pending_cleanup: List[Tuple[str, str]] = []
        # No indexes to create. HydraDB matches nodes by the integer id.
        self.create_graph(getattr(graph_store.get_config(), "name", "") or "")

    @property
    def graph_store(self) -> HydraDBStore:
        """Get the graph store."""
        return self._graph_store  # type: ignore[return-value]

    def get_graph_config(self):
        """Get the graph store config."""
        return self.graph_store.get_config()

    def get_vertex_type(self) -> str:
        """Get the entity label."""
        return _ident(self.get_graph_config().vertex_type, "vertex type")

    def get_edge_type(self) -> str:
        """Get the relation type."""
        return _ident(self.get_graph_config().edge_type, "edge type")

    def _document_type(self) -> str:
        return _ident(self.get_graph_config().document_type, "document type")

    def _chunk_type(self) -> str:
        return _ident(self.get_graph_config().chunk_type, "chunk type")

    def _include_type(self) -> str:
        return _ident(self.get_graph_config().include_type, "include type")

    def _next_type(self) -> str:
        return _ident(self.get_graph_config().next_type, "next type")

    def _run(self, query: str, **params: Any) -> List[Any]:
        with self._write_lock:
            return self.graph_store.conn.run(query, **params)

    def _logical_vertex_type(self, storage_label: Optional[str]) -> Optional[str]:
        if not storage_label:
            return storage_label
        mapping = {
            self.get_vertex_type(): GraphElemType.ENTITY.value,
            self._chunk_type(): GraphElemType.CHUNK.value,
            self._document_type(): GraphElemType.DOCUMENT.value,
        }
        return mapping.get(storage_label, storage_label)

    def _logical_edge_type(
        self, rel_type: str, src_label: Optional[str], dst_label: Optional[str]
    ) -> str:
        if rel_type == self.get_edge_type():
            return GraphElemType.RELATION.value
        if rel_type == self._next_type():
            return GraphElemType.CHUNK_NEXT_CHUNK.value
        if rel_type == self._include_type():
            src = self._logical_vertex_type(src_label)
            dst = self._logical_vertex_type(dst_label)
            if src == GraphElemType.DOCUMENT.value and dst == GraphElemType.CHUNK.value:
                return GraphElemType.DOCUMENT_INCLUDE_CHUNK.value
            if src == GraphElemType.CHUNK.value and dst == GraphElemType.CHUNK.value:
                return GraphElemType.CHUNK_INCLUDE_CHUNK.value
            if src == GraphElemType.CHUNK.value and dst == GraphElemType.ENTITY.value:
                return GraphElemType.CHUNK_INCLUDE_ENTITY.value
            return GraphElemType.INCLUDE.value
        return rel_type

    def _run_batches(self, query: str, rows: List[Dict[str, Any]]) -> None:
        if not rows:
            return
        for batch in _batches(rows):
            self._run(query, rows=batch)

    async def discover_communities(self, **kwargs) -> List[str]:
        """Return ``_community_id`` values already stored on entities.

        ``IS NULL`` and ``DISTINCT`` inside ``count()`` are rejected.
        ``DISTINCT`` on the projection itself is accepted. Nulls are dropped
        here because a missing property comes back as None, not as a row the
        ``WHERE`` clause can filter.
        """
        del kwargs
        return await asyncio.to_thread(self._discover_communities)

    def _discover_communities(self) -> List[str]:
        query = (
            f"MATCH (n:{self.get_vertex_type()}) "
            "RETURN DISTINCT n._community_id AS community_id"
        )
        community_ids: List[str] = []
        seen = set()
        for record in self._run(query):
            community_id = record.get("community_id")
            if community_id is None or community_id in seen:
                continue
            seen.add(community_id)
            community_ids.append(str(community_id))
        logger.info("Discovered %d communities.", len(community_ids))
        return community_ids

    async def get_community(self, community_id: str) -> Community:
        """Get one community by the ``_community_id`` property."""
        return await asyncio.to_thread(self._get_community, community_id)

    def _get_community(self, community_id: str) -> Community:
        entity = self.get_vertex_type()
        relation = self.get_edge_type()
        vertex_query = f"""
        MATCH (n:{entity})
        WHERE n._community_id = $community_id
        RETURN n.vid AS vid, n.name AS name, n.description AS description,
               n._document_id AS document_id, n._chunk_id AS chunk_id,
               n._community_id AS community_id
        """
        # Undirected patterns are rejected, so the edge is directed and the
        # filter covers either end.
        edge_query = f"""
        MATCH (n:{entity})-[r:{relation}]->(m:{entity})
        WHERE n._community_id = $community_id
           OR m._community_id = $community_id
        RETURN n.vid AS svid, m.vid AS tvid, r.name AS name,
               r.description AS description, r._chunk_id AS chunk_id
        """
        graph = MemoryGraph()
        for record in self._run(vertex_query, community_id=community_id):
            graph.upsert_vertex(self._entity_vertex(record))
        for record in self._run(edge_query, community_id=community_id):
            self._append_named_edge(graph, record, relation)
        return Community(id=community_id, data=graph)

    def get_triplets(self, subj: str) -> List[Tuple[str, str]]:
        """Get ``(predicate, object)`` pairs leaving ``subj``.

        ``type(r)`` is not a legal projection. The predicate is the ``name``
        property written by :meth:`insert_triplet`.
        """
        entity = self.get_vertex_type()
        relation = self.get_edge_type()
        query = f"""
        MATCH (n1:{entity} {{id: $id}})-[r:{relation}]->(n2:{entity})
        RETURN r.name AS rel, n2.vid AS obj
        LIMIT {self.MAX_QUERY_LIMIT}
        """
        data = self._run(query, id=vertex_key(entity, subj))
        return [(record["rel"], record["obj"]) for record in data]

    def get_document_vertex(self, doc_name: str) -> Vertex:
        """Get the document vertex whose ``name`` is ``doc_name``.

        Returns None when no document has that name. There is no schema index
        on ``name``, so this is a label scan.
        """
        document = self._document_type()
        query = f"""
        MATCH (n:{document})
        WHERE n.name = $doc_name
        RETURN n.vid AS vid, n.name AS name, n.content AS content
        LIMIT 1
        """
        rows = self._run(query, doc_name=doc_name)
        if not rows:
            return None  # type: ignore[return-value]
        record = rows[0]
        return self._typed_vertex(
            record.get("vid"),
            record.get("name"),
            document,
            content=record.get("content") or "",
        )

    def get_schema(self, refresh: bool = False) -> str:
        """Return the element types this adapter writes.

        ``CALL db.labels()`` and ``CALL db.relationshipTypes()`` are not
        implemented. The schema is the configured labels, not a catalog read.
        """
        del refresh
        schema = {
            "node_labels": [
                self._document_type(),
                self._chunk_type(),
                self.get_vertex_type(),
            ],
            "relationship_types": [
                self.get_edge_type(),
                self._include_type(),
                self._next_type(),
            ],
        }
        return json.dumps(schema)

    def get_full_graph(self, limit: Optional[int] = None) -> Graph:
        """Get a bounded copy of the graph this adapter writes.

        ``MATCH (n)-[r]-(m) RETURN n, r, m`` is rejected (undirected, no
        relationship type, and ``RETURN`` of a node). Each label and each
        directed relationship type is scanned on its own. ``limit`` applies to
        each scan.
        """
        limit = self._limit(limit)
        graph = MemoryGraph()
        self._load_label(
            graph,
            self.get_vertex_type(),
            (
                "n.vid AS vid, n.name AS name, n.description AS description, "
                "n._document_id AS document_id, n._chunk_id AS chunk_id, "
                "n._community_id AS community_id"
            ),
            limit,
            self._entity_vertex,
        )
        self._load_label(
            graph,
            self._chunk_type(),
            "n.vid AS vid, n.name AS name, n.content AS content",
            limit,
            lambda record: self._typed_vertex(
                record.get("vid"),
                record.get("name"),
                self._chunk_type(),
                content=record.get("content") or "",
            ),
        )
        self._load_label(
            graph,
            self._document_type(),
            "n.vid AS vid, n.name AS name, n.content AS content",
            limit,
            lambda record: self._typed_vertex(
                record.get("vid"),
                record.get("name"),
                self._document_type(),
                content=record.get("content") or "",
            ),
        )
        patterns = (
            (self.get_vertex_type(), self.get_edge_type(), self.get_vertex_type()),
            (self._document_type(), self._include_type(), self._chunk_type()),
            (self._chunk_type(), self._include_type(), self._chunk_type()),
            (self._chunk_type(), self._include_type(), self.get_vertex_type()),
            (self._chunk_type(), self._next_type(), self._chunk_type()),
        )
        for src, rel, dst in patterns:
            self._load_edges(graph, src, rel, dst, limit)
        return graph

    def upsert_entities(self, entities: Iterator[Vertex]) -> None:
        """Upsert entity vertices."""
        label = self.get_vertex_type()
        rows = []
        for entity in entities:
            rows.append(
                {
                    "id": vertex_key(label, entity.vid),
                    "vid": _text(entity.vid),
                    "name": _text(entity.name or entity.vid),
                    "description": _text(entity.get_prop("description")),
                    "document_id": _text(entity.get_prop("_document_id"), "0"),
                    "chunk_id": _text(entity.get_prop("_chunk_id"), "0"),
                    "community_id": _text(entity.get_prop("_community_id"), "0"),
                }
            )
        extra = (
            ", n.description = row.description, "
            "n._document_id = row.document_id, "
            "n._chunk_id = row.chunk_id, "
            "n._community_id = row.community_id"
        )
        self._run_batches(self._node_upsert(label, extra), rows)

    def upsert_edge(
        self,
        edges: Iterator[Edge],
        edge_type: str,
        src_type: str,
        dst_type: str,
    ) -> None:
        """Upsert directed edges.

        Endpoints must already exist. ``MATCH`` of a missing id writes nothing.
        """
        src_type = _ident(src_type, "source label")
        dst_type = _ident(dst_type, "target label")
        edge_type = _ident(edge_type, "relationship type")
        rows = []
        for edge in edges:
            rows.append(
                {
                    "sid": vertex_key(src_type, edge.sid),
                    "tid": vertex_key(dst_type, edge.tid),
                    "eid": edge_key(edge_type, edge.sid, edge.tid, edge.name),
                    "name": _text(edge.name),
                    "description": _text(edge.get_prop("description")),
                    "chunk_id": _text(edge.get_prop("_chunk_id")),
                }
            )
        query = f"""
        UNWIND $rows AS row
        MATCH (src:{src_type} {{id: row.sid}}), (dst:{dst_type} {{id: row.tid}})
        MERGE (src)-[r:{edge_type} {{id: row.eid}}]->(dst)
        SET r.name = row.name, r.description = row.description,
            r._chunk_id = row.chunk_id
        """
        self._run_batches(query, rows)

    def upsert_chunks(self, chunks: Iterator[Union[Vertex, ParagraphChunk]]) -> None:
        """Upsert chunk vertices."""
        label = self._chunk_type()
        rows = [self._chunk_row(label, chunk) for chunk in chunks]
        extra = ", n.content = row.content"
        self._run_batches(self._node_upsert(label, extra), rows)

    def upsert_documents(
        self, documents: Iterator[Union[Vertex, ParagraphChunk]]
    ) -> None:
        """Upsert document vertices."""
        label = self._document_type()
        rows = []
        for document in documents:
            if isinstance(document, ParagraphChunk):
                vid = document.chunk_id
                name = document.chunk_name or vid
                content = document.content or ""
            else:
                vid = document.vid
                name = document.name or vid
                content = document.get_prop("content") or ""
            rows.append(
                {
                    "id": vertex_key(label, vid),
                    "vid": _text(vid),
                    "name": _text(name),
                    "content": _text(content),
                }
            )
        extra = ", n.content = row.content"
        self._run_batches(self._node_upsert(label, extra), rows)

    def insert_triplet(self, subj: str, rel: str, obj: str) -> None:
        """Insert one subject-predicate-object triple."""
        self.upsert_entities(
            iter(
                [
                    Vertex(vid=subj, name=subj),
                    Vertex(vid=obj, name=obj),
                ]
            )
        )
        self.upsert_edge(
            iter([Edge(sid=subj, tid=obj, name=rel)]),
            self.get_edge_type(),
            self.get_vertex_type(),
            self.get_vertex_type(),
        )

    def upsert_graph(self, graph: Graph) -> None:
        """Add a document/chunk/entity graph."""
        documents = graph.vertices(
            filter_fn=lambda vertex: (
                vertex.get_prop("vertex_type") == GraphElemType.DOCUMENT.value
            )
        )
        chunks = graph.vertices(
            filter_fn=lambda vertex: (
                vertex.get_prop("vertex_type") == GraphElemType.CHUNK.value
            )
        )
        entities = graph.vertices(
            filter_fn=lambda vertex: (
                vertex.get_prop("vertex_type") == GraphElemType.ENTITY.value
            )
        )
        doc_include_chunk = graph.edges(
            filter_fn=lambda edge: (
                edge.get_prop("edge_type") == GraphElemType.DOCUMENT_INCLUDE_CHUNK.value
            )
        )
        chunk_include_chunk = graph.edges(
            filter_fn=lambda edge: (
                edge.get_prop("edge_type") == GraphElemType.CHUNK_INCLUDE_CHUNK.value
            )
        )
        chunk_include_entity = graph.edges(
            filter_fn=lambda edge: (
                edge.get_prop("edge_type") == GraphElemType.CHUNK_INCLUDE_ENTITY.value
            )
        )
        chunk_next_chunk = graph.edges(
            filter_fn=lambda edge: (
                edge.get_prop("edge_type") == GraphElemType.CHUNK_NEXT_CHUNK.value
            )
        )
        relation = graph.edges(
            filter_fn=lambda edge: (
                edge.get_prop("edge_type") == GraphElemType.RELATION.value
            )
        )

        # Vertices first. An edge batch matches existing endpoints and does
        # not create them.
        self.upsert_entities(entities)
        self.upsert_chunks(chunks)
        self.upsert_documents(documents)
        self.upsert_edge(
            doc_include_chunk,
            self._include_type(),
            self._document_type(),
            self._chunk_type(),
        )
        self.upsert_edge(
            chunk_include_chunk,
            self._include_type(),
            self._chunk_type(),
            self._chunk_type(),
        )
        self.upsert_edge(
            chunk_include_entity,
            self._include_type(),
            self._chunk_type(),
            self.get_vertex_type(),
        )
        self.upsert_edge(
            chunk_next_chunk,
            self._next_type(),
            self._chunk_type(),
            self._chunk_type(),
        )
        self.upsert_edge(
            relation,
            self.get_edge_type(),
            self.get_vertex_type(),
            self.get_vertex_type(),
        )

    def upsert_doc_include_chunk(self, chunk: ParagraphChunk) -> None:
        """Write document -include-> chunk using the chunk's parent id."""
        if not chunk.chunk_parent_id or not chunk.chunk_parent_name:
            raise ValueError(
                "Chunk parent ID and name are required (document_include_chunk)"
            )
        # Create the parent if it is missing. Do not rewrite content: the
        # parent vertex here has no content property, and writing "" would
        # erase a document that was stored earlier.
        self._ensure_document(chunk.chunk_parent_id, chunk.chunk_parent_name)
        self.upsert_chunks(iter([chunk]))
        self.upsert_edge(
            iter(
                [
                    Edge(
                        sid=chunk.chunk_parent_id,
                        tid=chunk.chunk_id,
                        name=self._include_type(),
                        edge_type=GraphElemType.DOCUMENT_INCLUDE_CHUNK.value,
                    )
                ]
            ),
            self._include_type(),
            self._document_type(),
            self._chunk_type(),
        )

    def upsert_chunk_include_chunk(self, chunk: ParagraphChunk) -> None:
        """Write parent chunk -include-> chunk."""
        if not chunk.chunk_parent_id or not chunk.chunk_parent_name:
            raise ValueError(
                "Chunk parent ID and name are required (chunk_include_chunk)"
            )
        parent = Vertex(
            vid=chunk.chunk_parent_id,
            name=chunk.chunk_parent_name,
            content=chunk.parent_content or "",
            vertex_type=GraphElemType.CHUNK.value,
        )
        self.upsert_chunks(iter([parent, chunk]))
        self.upsert_edge(
            iter(
                [
                    Edge(
                        sid=chunk.chunk_parent_id,
                        tid=chunk.chunk_id,
                        name=self._include_type(),
                        edge_type=GraphElemType.CHUNK_INCLUDE_CHUNK.value,
                    )
                ]
            ),
            self._include_type(),
            self._chunk_type(),
            self._chunk_type(),
        )

    def upsert_chunk_next_chunk(
        self, chunk: ParagraphChunk, next_chunk: ParagraphChunk
    ):
        """Write chunk -next-> next_chunk."""
        self.upsert_chunks(iter([chunk, next_chunk]))
        self.upsert_edge(
            iter(
                [
                    Edge(
                        sid=chunk.chunk_id,
                        tid=next_chunk.chunk_id,
                        name=self._next_type(),
                        edge_type=GraphElemType.CHUNK_NEXT_CHUNK.value,
                    )
                ]
            ),
            self._next_type(),
            self._chunk_type(),
            self._chunk_type(),
        )

    def upsert_chunk_include_entity(
        self, chunk: ParagraphChunk, entity: Vertex
    ) -> None:
        """Write chunk -include-> entity."""
        self.upsert_chunks(iter([chunk]))
        self.upsert_entities(iter([entity]))
        self.upsert_edge(
            iter(
                [
                    Edge(
                        sid=chunk.chunk_id,
                        tid=entity.vid,
                        name=self._include_type(),
                        edge_type=GraphElemType.CHUNK_INCLUDE_ENTITY.value,
                        _chunk_id=chunk.chunk_id,
                    )
                ]
            ),
            self._include_type(),
            self._chunk_type(),
            self.get_vertex_type(),
        )

    def delete_document(self, chunk_id: str) -> None:
        """Delete chunks and the relations tagged with those chunk ids.

        ``IN`` and ``NOT EXISTS`` are not supported, so the chunk ids are a
        batch of ``DETACH DELETE`` and relation delete is a batch match on
        ``_chunk_id``. Nodes that were only hanging off the deleted chunks are
        removed afterwards when every known edge type around them is gone.
        """
        chunk_ids = [part.strip() for part in chunk_id.split(",") if part.strip()]
        if not chunk_ids:
            return
        neighbors = self._chunk_neighbors(chunk_ids)
        seen = set(neighbors)
        for item in self._pending_cleanup:
            if item not in seen:
                neighbors.append(item)
                seen.add(item)
        # Keep the neighbor list until cleanup finishes so a retry after a
        # failed relation delete can still find isolated vertices.
        self._pending_cleanup = list(neighbors)
        self._delete_vertices(self._chunk_type(), chunk_ids)
        self._delete_relations_by_chunk(chunk_ids)
        self._delete_if_isolated(neighbors)
        self._pending_cleanup = []

    def delete_triplet(self, sub: str, rel: str, obj: str) -> None:
        """Delete one relation edge."""
        entity = self.get_vertex_type()
        relation = self.get_edge_type()
        query = f"""
        MATCH (n1:{entity} {{id: $sid}})-[r:{relation}]->(n2:{entity} {{id: $tid}})
        WHERE r.name = $rel
        DELETE r
        """
        self._run(
            query,
            sid=vertex_key(entity, sub),
            tid=vertex_key(entity, obj),
            rel=rel,
        )

    def drop(self) -> None:
        """Drop everything this adapter writes in the configured graph."""
        self.truncate()

    def create_graph(self, graph_name: str) -> None:
        """Nothing to create.

        HydraDB has no schema and no secondary indexes. The graph id is the
        Bolt database selected when the store connected.
        """
        logger.info(
            "HydraDB graph %s is ready. No label or index DDL is required.",
            graph_name or self.graph_store._database,
        )

    def create_graph_label(
        self,
        graph_elem_type: GraphElemType,
        graph_properties: List[Dict[str, Union[str, bool]]],
    ) -> None:
        """Labels appear on the first write. There is no label DDL."""
        del graph_properties
        logger.info(
            "HydraDB: label %s is created when the first vertex or edge is written.",
            graph_elem_type.value,
        )

    def truncate(self) -> None:
        """Delete every vertex of the configured labels, and their edges.

        An unlabelled ``MATCH (n) DETACH DELETE n`` is rejected. Deleting each
        known label with ``DETACH DELETE`` removes the edges on those vertices.
        """
        logger.warning("Truncating HydraDB graph %s", self.graph_store._database)
        for label in (
            self.get_vertex_type(),
            self._chunk_type(),
            self._document_type(),
        ):
            self._run(f"MATCH (n:{label}) DETACH DELETE n")

    def check_label(self, graph_elem_type: GraphElemType) -> bool:
        """HydraDB has no label catalog. Writes create labels as they go."""
        del graph_elem_type
        return True

    def explore_trigraph(
        self,
        subs: Union[List[str], List[List[float]]],
        topk: Optional[int] = None,
        score_threshold: Optional[float] = None,
        direct: Direction = Direction.BOTH,
        depth: int = 3,
        fan: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> MemoryGraph:
        """Walk relation edges from each subject up to ``depth`` hops.

        ``algo.SSpaths`` is the call that returns a path object. ``relDirection``
        ``both`` covers :class:`Direction.BOTH` in one request. ``pathCount`` is
        the cap on paths, not a guarantee that every path was returned.
        """
        del topk, score_threshold, fan
        graph = MemoryGraph()
        if not subs:
            return graph
        depth = self._depth(depth)
        path_count = self._limit(limit)
        direction = _DIRECTION.get(direct, "both")
        relation = self.get_edge_type()
        entity = self.get_vertex_type()
        query = f"""
        CALL algo.SSpaths({{
          sourceNode: $source,
          relTypes: ['{relation}'],
          maxLen: $depth,
          relDirection: $direction,
          pathCount: $path_count
        }})
        YIELD path
        RETURN path
        """
        skipped_vectors = 0
        for sub in subs:
            if isinstance(sub, list):
                skipped_vectors += 1
                continue
            try:
                rows = self._run(
                    query,
                    source=vertex_key(entity, str(sub)),
                    depth=depth,
                    direction=direction,
                    path_count=path_count,
                )
            except Exception as exc:
                logger.error("Failed to explore trigraph from %s: %s", sub, exc)
                continue
            for record in rows:
                self._add_path(graph, record.get("path"))
        if skipped_vectors:
            logger.warning(
                "HydraDB does not support embedding similarity search. "
                "Skipped %d vector input(s).",
                skipped_vectors,
            )
        return graph

    def explore_docgraph_with_entities(
        self,
        subs: List[str],
        topk: Optional[int] = None,
        score_threshold: Optional[float] = None,
        direct: Direction = Direction.BOTH,
        depth: int = 3,
        fan: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> MemoryGraph:
        """Return document to chunk to entity chains, including nested chunks.

        Hierarchical ingest writes document -> parent chunk -> leaf chunk ->
        entity. The leaf is often not a direct document child, so the walk
        starts at the entity and climbs include edges up to the document.
        """
        del topk, score_threshold, direct, depth, fan
        graph = MemoryGraph()
        if not subs:
            return graph
        limit = self._limit(limit)
        chunk = self._chunk_type()
        entity = self.get_vertex_type()
        include = self._include_type()
        chunk_query = f"""
        MATCH (c:{chunk})-[:{include}]->(e:{entity} {{id: $id}})
        RETURN c.vid AS cvid, c.name AS cname, c.content AS content,
               e.vid AS evid, e.name AS ename
        LIMIT {limit}
        """
        for sub in subs:
            if isinstance(sub, list):
                logger.warning("HydraDB does not support embedding similarity search.")
                continue
            try:
                rows = self._run(chunk_query, id=vertex_key(entity, str(sub)))
            except Exception as exc:
                logger.error("Failed to explore docgraph for %s: %s", sub, exc)
                continue
            for record in rows:
                self._add_entity_chunk(graph, record, chunk, entity, include)
                cvid = record.get("cvid")
                if cvid:
                    self._attach_document_chain(graph, str(cvid))
        return graph

    def explore_docgraph_without_entities(
        self,
        subs: Union[List[str], List[List[float]]],
        topk: Optional[int] = None,
        score_threshold: Optional[float] = None,
        direct: Direction = Direction.BOTH,
        depth: int = 3,
        fan: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> MemoryGraph:
        """Find chunks whose text contains a keyword, plus their document.

        ``CONTAINS`` is rejected. Chunk bodies are read with ``LIMIT`` and
        filtered in process. A keyword past the scan limit is missed. The
        comparison is case-sensitive, matching Neo4j ``CONTAINS``.
        """
        del topk, score_threshold, direct, depth, fan
        graph = MemoryGraph()
        if not subs:
            return graph
        limit = self._limit(limit)
        keywords = []
        for sub in subs:
            if isinstance(sub, list):
                logger.warning("HydraDB does not support embedding similarity search.")
                continue
            keywords.append(str(sub))
        if not keywords:
            return graph

        chunk = self._chunk_type()
        # Scan bound is independent of how many hits the caller asked for.
        scan = max(limit, self.MAX_QUERY_LIMIT)
        chunk_query = f"""
        MATCH (c:{chunk})
        RETURN c.vid AS vid, c.name AS name, c.content AS content
        LIMIT {scan}
        """
        try:
            chunk_rows = list(self._run(chunk_query))
        except Exception as exc:
            logger.error("Failed to scan chunks for keywords: %s", exc)
            return graph

        matched = 0
        for record in chunk_rows:
            if matched >= limit:
                break
            content = record.get("content") or ""
            if not any(keyword in content for keyword in keywords):
                continue
            matched += 1
            cvid = str(record.get("vid"))
            graph.upsert_vertex(
                self._typed_vertex(
                    cvid,
                    record.get("name"),
                    chunk,
                    content=content,
                )
            )
            # Resolve the document from this chunk, including parent chunks.
            # A separate global link scan can miss the matching include edge.
            self._attach_document_chain(graph, cvid)
        return graph

    def query(self, query: str, **kwargs) -> MemoryGraph:
        """Run Cypher and collect any path, node, or relationship values.

        HydraDB only executes its openCypher subset. A statement it rejects
        is logged and returned as an empty graph, same as the Neo4j adapter.
        Property-only projections do not become vertices. Use the explore
        methods for those.
        """
        graph = MemoryGraph()
        try:
            for record in self._run(query, **kwargs):
                for _key, value in record.items():
                    self._add_value(graph, value)
        except Exception as exc:
            logger.error("Query execution failed: %s\nQuery: %s", exc, query)
        return graph

    async def stream_query(  # type: ignore[override]
        self, query: str, **kwargs
    ) -> AsyncGenerator[Graph, None]:
        """Yield the whole result. HydraDB queries are not streamed here.

        The base method is annotated as a coroutine that returns a generator.
        Callers iterate it, which is what TuGraph does too.
        """
        yield await asyncio.to_thread(self.query, query, **kwargs)

    def _node_upsert(self, label: str, extra_assignments: str) -> str:
        # The label has to be in SET, and every value has to be a row field.
        # A literal in SET is rejected ("must read fields from the row map").
        return f"""
        UNWIND $rows AS row
        MERGE (n {{id: row.id}})
        SET n:{label}, n.vid = row.vid, n.name = row.name{extra_assignments}
        """

    def _ensure_document(self, vid: str, name: str) -> None:
        """Create a document vertex without touching stored content."""
        label = self._document_type()
        query = f"""
        UNWIND $rows AS row
        MERGE (n {{id: row.id}})
        SET n:{label}, n.vid = row.vid, n.name = row.name
        """
        self._run(
            query,
            rows=[
                {
                    "id": vertex_key(label, vid),
                    "vid": _text(vid),
                    "name": _text(name, vid),
                }
            ],
        )

    def _chunk_row(
        self, label: str, chunk: Union[Vertex, Chunk, ParagraphChunk]
    ) -> Dict:
        if isinstance(chunk, Vertex):
            vid = chunk.vid
            name = chunk.name or vid
            content = chunk.get_prop("content") or ""
        else:
            # GraphRAG passes base Chunk objects into upsert_chunk_include_entity.
            vid = chunk.chunk_id
            name = chunk.chunk_name or vid
            content = chunk.content or ""
        return {
            "id": vertex_key(label, vid),
            "vid": _text(vid),
            "name": _text(name),
            "content": _text(content),
        }

    def _limit(self, limit: Optional[int]) -> int:
        if limit is None:
            return self.MAX_QUERY_LIMIT
        if limit <= 0:
            raise ValueError("Limit must be greater than 0.")
        return int(limit)

    def _depth(self, depth: int) -> int:
        if depth <= 0:
            return 3
        if depth > _MAX_DEPTH:
            logger.info("Clamping explore depth %s to %s.", depth, _MAX_DEPTH)
            return _MAX_DEPTH
        return int(depth)

    def _load_label(self, graph, label, projection, limit, build) -> None:
        query = f"MATCH (n:{label}) RETURN {projection} LIMIT {int(limit)}"
        for record in self._run(query):
            vertex = build(record)
            if vertex is not None and vertex.vid:
                graph.upsert_vertex(vertex)

    def _load_edges(self, graph, src: str, rel: str, dst: str, limit: int) -> None:
        query = f"""
        MATCH (s:{src})-[r:{rel}]->(t:{dst})
        RETURN s.vid AS svid, t.vid AS tvid, r.name AS name,
               r.description AS description, r._chunk_id AS chunk_id
        LIMIT {int(limit)}
        """
        for record in self._run(query):
            self._append_named_edge(graph, record, rel, src, dst)

    def _entity_vertex(self, record) -> Optional[Vertex]:
        vid = record.get("vid")
        if not vid:
            return None
        return self._typed_vertex(
            vid,
            record.get("name"),
            self.get_vertex_type(),
            description=record.get("description") or "",
            _document_id=record.get("document_id") or "",
            _chunk_id=record.get("chunk_id") or "",
            _community_id=record.get("community_id") or "",
        )

    def _typed_vertex(self, vid, name, vertex_type: str, **props) -> Optional[Vertex]:
        if not vid:
            return None
        props = {key: value for key, value in props.items() if value is not None}
        props["vertex_type"] = self._logical_vertex_type(vertex_type)
        props["id"] = str(vid)
        return Vertex(vid=str(vid), name=_text(name, str(vid)), **props)

    def _append_named_edge(
        self,
        graph: MemoryGraph,
        record,
        rel_type: str,
        src_label: Optional[str] = None,
        dst_label: Optional[str] = None,
    ) -> None:
        svid = record.get("svid")
        tvid = record.get("tvid")
        if not svid or not tvid:
            return
        name = record.get("name") or rel_type
        props = {"edge_type": self._logical_edge_type(rel_type, src_label, dst_label)}
        description = record.get("description")
        chunk_id = record.get("chunk_id")
        if description is not None:
            props["description"] = description
        if chunk_id is not None:
            props["_chunk_id"] = chunk_id
        graph.append_edge(Edge(sid=str(svid), tid=str(tvid), name=str(name), **props))

    def _add_include_chain(
        self, graph, record, document: str, chunk: str, entity: str, include: str
    ) -> None:
        dvid = record.get("dvid")
        cvid = record.get("cvid")
        evid = record.get("evid")
        if dvid:
            graph.upsert_vertex(self._typed_vertex(dvid, record.get("dname"), document))
        if cvid:
            graph.upsert_vertex(
                self._typed_vertex(
                    cvid,
                    record.get("cname"),
                    chunk,
                    content=record.get("content") or "",
                )
            )
        if evid:
            graph.upsert_vertex(self._typed_vertex(evid, record.get("ename"), entity))
        if dvid and cvid:
            graph.append_edge(
                Edge(
                    sid=str(dvid),
                    tid=str(cvid),
                    name=include,
                    edge_type=GraphElemType.DOCUMENT_INCLUDE_CHUNK.value,
                )
            )
        if cvid and evid:
            graph.append_edge(
                Edge(
                    sid=str(cvid),
                    tid=str(evid),
                    name=include,
                    edge_type=GraphElemType.CHUNK_INCLUDE_ENTITY.value,
                )
            )

    def _add_entity_chunk(self, graph, record, chunk: str, entity: str, include: str):
        cvid = record.get("cvid")
        evid = record.get("evid")
        if cvid:
            graph.upsert_vertex(
                self._typed_vertex(
                    cvid,
                    record.get("cname"),
                    chunk,
                    content=record.get("content") or "",
                )
            )
        if evid:
            graph.upsert_vertex(self._typed_vertex(evid, record.get("ename"), entity))
        if cvid and evid:
            graph.append_edge(
                Edge(
                    sid=str(cvid),
                    tid=str(evid),
                    name=include,
                    edge_type=GraphElemType.CHUNK_INCLUDE_ENTITY.value,
                )
            )

    def _attach_document_chain(self, graph: MemoryGraph, chunk_vid: str) -> None:
        """Walk include parents from ``chunk_vid`` up to the document."""
        document = self._document_type()
        chunk = self._chunk_type()
        include = self._include_type()
        current = chunk_vid
        seen = {chunk_vid}
        for _ in range(self.MAX_HIERARCHY_LEVEL):
            node_id = vertex_key(chunk, current)
            doc_rows = self._run(
                f"""
                MATCH (d:{document})-[:{include}]->(c:{chunk} {{id: $id}})
                RETURN d.vid AS dvid, d.name AS dname
                LIMIT 1
                """,
                id=node_id,
            )
            if doc_rows:
                dvid = doc_rows[0].get("dvid")
                if dvid:
                    graph.upsert_vertex(
                        self._typed_vertex(dvid, doc_rows[0].get("dname"), document)
                    )
                    graph.append_edge(
                        Edge(
                            sid=str(dvid),
                            tid=current,
                            name=include,
                            edge_type=GraphElemType.DOCUMENT_INCLUDE_CHUNK.value,
                        )
                    )
                return
            parent_rows = self._run(
                f"""
                MATCH (p:{chunk})-[:{include}]->(c:{chunk} {{id: $id}})
                RETURN p.vid AS pvid, p.name AS pname, p.content AS content
                LIMIT 1
                """,
                id=node_id,
            )
            if not parent_rows:
                return
            pvid = parent_rows[0].get("pvid")
            if not pvid or str(pvid) in seen:
                return
            pvid = str(pvid)
            seen.add(pvid)
            graph.upsert_vertex(
                self._typed_vertex(
                    pvid,
                    parent_rows[0].get("pname"),
                    chunk,
                    content=parent_rows[0].get("content") or "",
                )
            )
            graph.append_edge(
                Edge(
                    sid=pvid,
                    tid=current,
                    name=include,
                    edge_type=GraphElemType.CHUNK_INCLUDE_CHUNK.value,
                )
            )
            current = pvid

    def _delete_vertices(self, label: str, vids: Iterable[str]) -> None:
        # A label on the UNWIND node pattern is rejected. The integer id is
        # already unique per label, so the match does not need one.
        rows = [{"id": vertex_key(label, vid)} for vid in vids]
        query = """
        UNWIND $rows AS row
        MATCH (n {id: row.id})
        DETACH DELETE n
        """
        self._run_batches(query, rows)

    def _delete_relations_by_chunk(self, chunk_ids: Sequence[str]) -> None:
        relation = self.get_edge_type()
        rows = [{"chunk_id": chunk_id} for chunk_id in chunk_ids]
        query = f"""
        UNWIND $rows AS row
        MATCH ()-[r:{relation} {{_chunk_id: row.chunk_id}}]->()
        DELETE r
        """
        self._run_batches(query, rows)

    def _chunk_neighbors(self, chunk_ids: Sequence[str]) -> List[Tuple[str, str]]:
        """Vertices one hop off these chunks, collected before the chunks go."""
        chunk = self._chunk_type()
        document = self._document_type()
        entity = self.get_vertex_type()
        include = self._include_type()
        nxt = self._next_type()
        patterns = (
            (
                document,
                f"MATCH (n:{document})-[:{include}]->(c:{chunk} {{id: $id}}) "
                "RETURN n.vid AS vid",
            ),
            (
                entity,
                f"MATCH (c:{chunk} {{id: $id}})-[:{include}]->(n:{entity}) "
                "RETURN n.vid AS vid",
            ),
            (
                chunk,
                f"MATCH (n:{chunk})-[:{include}]->(c:{chunk} {{id: $id}}) "
                "RETURN n.vid AS vid",
            ),
            (
                chunk,
                f"MATCH (c:{chunk} {{id: $id}})-[:{include}]->(n:{chunk}) "
                "RETURN n.vid AS vid",
            ),
            (
                chunk,
                f"MATCH (n:{chunk})-[:{nxt}]->(c:{chunk} {{id: $id}}) "
                "RETURN n.vid AS vid",
            ),
            (
                chunk,
                f"MATCH (c:{chunk} {{id: $id}})-[:{nxt}]->(n:{chunk}) "
                "RETURN n.vid AS vid",
            ),
        )
        found: List[Tuple[str, str]] = []
        seen = set()
        for vid in chunk_ids:
            node_id = vertex_key(chunk, vid)
            for label, query in patterns:
                for record in self._run(query, id=node_id):
                    neighbor = record.get("vid")
                    if not neighbor:
                        continue
                    neighbor = str(neighbor)
                    if label == chunk and neighbor in chunk_ids:
                        continue
                    key = (label, neighbor)
                    if key in seen:
                        continue
                    seen.add(key)
                    found.append(key)
        return found

    def _delete_if_isolated(self, vertices: Sequence[Tuple[str, str]]) -> None:
        include = self._include_type()
        nxt = self._next_type()
        relation = self.get_edge_type()
        for label, vid in vertices:
            if self._degree(label, vid, include, nxt, relation) == 0:
                self._delete_vertices(label, [vid])

    def _degree(
        self, label: str, vid: str, include: str, nxt: str, relation: str
    ) -> int:
        query = f"""
        MATCH (n:{label} {{id: $id}})-[:{include}]->() RETURN count(*) AS c
        UNION ALL
        MATCH (n:{label} {{id: $id}})<-[:{include}]-() RETURN count(*) AS c
        UNION ALL
        MATCH (n:{label} {{id: $id}})-[:{nxt}]->() RETURN count(*) AS c
        UNION ALL
        MATCH (n:{label} {{id: $id}})<-[:{nxt}]-() RETURN count(*) AS c
        UNION ALL
        MATCH (n:{label} {{id: $id}})-[:{relation}]->() RETURN count(*) AS c
        UNION ALL
        MATCH (n:{label} {{id: $id}})<-[:{relation}]-() RETURN count(*) AS c
        """
        total = 0
        for record in self._run(query, id=vertex_key(label, vid)):
            total += int(record.get("c") or 0)
        return total

    def _add_path(self, graph: MemoryGraph, path) -> None:
        if path is None:
            return
        nodes = getattr(path, "nodes", None) or []
        rels = getattr(path, "relationships", None) or []
        for node in nodes:
            vertex = self._node_to_vertex(node)
            if vertex is not None:
                graph.upsert_vertex(vertex)
        for rel in rels:
            edge = self._relationship_to_edge(rel)
            if edge is not None:
                graph.append_edge(edge)

    def _add_value(self, graph: MemoryGraph, value) -> None:
        if value is None:
            return
        if isinstance(value, (list, tuple)):
            for item in value:
                self._add_value(graph, item)
            return
        if _is_path(value):
            self._add_path(graph, value)
            return
        if _is_relationship(value):
            edge = self._relationship_to_edge(value)
            if edge is not None:
                graph.append_edge(edge)
            return
        if _is_node(value):
            vertex = self._node_to_vertex(value)
            if vertex is not None:
                graph.upsert_vertex(vertex)

    def _node_to_vertex(self, node) -> Optional[Vertex]:
        """Build a vertex from a Bolt node.

        Observed on HydraDB 0.5.0 with the neo4j driver: ``labels`` is a set,
        properties are ``items()`` and do not include the integer id, and
        ``element_id`` is that integer as a string. The original DB-GPT id is
        the ``vid`` property.
        """
        props = _items(node)
        labels = list(getattr(node, "labels", []) or [])
        vid = props.get("vid")
        if vid is None:
            vid = getattr(node, "element_id", None)
        if vid is None:
            return None
        vertex_type = labels[0] if labels else props.get("vertex_type")
        if vertex_type:
            props["vertex_type"] = self._logical_vertex_type(vertex_type)
        props["id"] = str(vid)
        name = props.pop("name", None) or str(vid)
        props.pop("vid", None)
        return Vertex(vid=str(vid), name=str(name), **props)

    def _relationship_to_edge(self, rel) -> Optional[Edge]:
        """Build an edge from a Bolt relationship.

        Direction comes from ``start_node`` / ``end_node``, which stay in the
        stored direction even when ``algo.SSpaths`` walked the edge backwards.
        """
        props = _items(rel)
        rel_type = getattr(rel, "type", None) or props.get("edge_type") or ""
        start, end = _endpoints(rel)
        src_label = None
        dst_label = None
        if start is None or end is None:
            svid = props.get("svid")
            tvid = props.get("tvid")
        else:
            svid = _items(start).get("vid") or getattr(start, "element_id", None)
            tvid = _items(end).get("vid") or getattr(end, "element_id", None)
            start_labels = list(getattr(start, "labels", []) or [])
            end_labels = list(getattr(end, "labels", []) or [])
            src_label = start_labels[0] if start_labels else None
            dst_label = end_labels[0] if end_labels else None
        if not svid or not tvid or not rel_type:
            return None
        props["edge_type"] = self._logical_edge_type(rel_type, src_label, dst_label)
        name = props.pop("name", None) or rel_type
        props.pop("svid", None)
        props.pop("tvid", None)
        return Edge(sid=str(svid), tid=str(tvid), name=str(name), **props)


def _items(value) -> Dict[str, Any]:
    items = getattr(value, "items", None)
    if callable(items):
        return dict(items())
    return {}


def _endpoints(rel):
    start = getattr(rel, "start_node", None)
    end = getattr(rel, "end_node", None)
    if start is not None and end is not None:
        return start, end
    nodes = getattr(rel, "nodes", None)
    if nodes and len(nodes) >= 2:
        return nodes[0], nodes[1]
    return None, None


def _is_path(value) -> bool:
    return hasattr(value, "nodes") and hasattr(value, "relationships")


def _is_relationship(value) -> bool:
    return hasattr(value, "type") and (
        hasattr(value, "start_node") or hasattr(value, "nodes")
    )


def _is_node(value) -> bool:
    return hasattr(value, "labels") and not hasattr(value, "type")
