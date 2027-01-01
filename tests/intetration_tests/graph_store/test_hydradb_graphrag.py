"""End-to-end GraphRAG against a live HydraDB node.

Skipped unless ``HYDRADB_HOST`` is set. Truncation also needs
``HYDRADB_ALLOW_TRUNCATE=true``. The knowledge space name
``hydradb_graphrag_e2e`` selects its own HydraDB tenant.

LLM and embedding calls are stubbed. Document load, GraphRAG ingest,
graph retrieval, HydraDB, and the factory path stay real.
"""

import hashlib
import os
from pathlib import Path

import pytest

from dbgpt.core.interface.embeddings import Embeddings
from dbgpt.core.interface.llm import LLMClient, ModelMetadata, ModelOutput, ModelRequest
from dbgpt_ext.rag.assembler import EmbeddingAssembler
from dbgpt_ext.rag.chunk_manager import ChunkParameters
from dbgpt_ext.rag.knowledge import KnowledgeFactory
from dbgpt_ext.storage.graph_store.factory import GraphStoreFactory
from dbgpt_ext.storage.graph_store.hydradb_store import HydraDBStoreConfig
from dbgpt_ext.storage.knowledge_graph.community_summary import (
    CommunitySummaryKnowledgeGraph,
)
from dbgpt_ext.storage.vector_store.chroma_store import ChromaVectorConfig

pytestmark = pytest.mark.skipif(
    not os.getenv("HYDRADB_HOST"),
    reason="HYDRADB_HOST is not set",
)

_SPACE = "hydradb_graphrag_e2e"
_DOC = Path(__file__).with_name("hydradb_graphrag.md")
_QUESTION = "How does DB-GPT query HydraDB?"

_GRAPH_TEXT = """Entities:
(HydraDB#graph database used as the GraphRAG store)
(DB-GPT#application that builds and queries the knowledge graph)
(Bolt#protocol DB-GPT uses to talk to HydraDB)

Relationships:
(DB-GPT#queries#HydraDB#DB-GPT queries HydraDB over Bolt)
(HydraDB#stores#DB-GPT#HydraDB stores the GraphRAG knowledge graph for DB-GPT)
"""


class _StubLLM(LLMClient):
    async def generate(
        self, request: ModelRequest, message_converter=None
    ) -> ModelOutput:
        text = ""
        for msg in request.get_messages():
            content = msg.content
            text += content if isinstance(content, str) else str(content)
        if "Keywords:" in text or "extract up to" in text:
            return ModelOutput(error_code=0, text="HydraDB,DB-GPT,Bolt")
        if (
            ("Entities:" in text and "[Results]" in text)
            or "Knowledge Graph Engineering" in text
            or "知识图谱工程" in text
        ):
            return ModelOutput(error_code=0, text=_GRAPH_TEXT)
        return ModelOutput(
            error_code=0,
            text=(
                "HydraDB stores the GraphRAG graph for DB-GPT and is queried over Bolt."
            ),
        )

    async def generate_stream(self, request, message_converter=None):
        yield await self.generate(request, message_converter)

    async def models(self):
        return [ModelMetadata(model="stub")]

    async def count_token(self, model: str, prompt: str) -> int:
        return max(1, len(prompt.split()))


class _StubEmbeddings(Embeddings):
    def _vec(self, text: str):
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return [b / 255.0 for b in digest[:8]]

    def embed_documents(self, texts):
        return [self._vec(item) for item in texts]

    def embed_query(self, text: str):
        return self._vec(text)


def _graph_config() -> HydraDBStoreConfig:
    return HydraDBStoreConfig(
        host=os.environ["HYDRADB_HOST"],
        port=int(os.environ.get("HYDRADB_PORT", "7687")),
        username=os.environ.get("HYDRADB_USER", "hydradb"),
        password=os.environ.get("HYDRADB_TOKEN")
        or os.environ.get("HYDRADB_PASSWORD", ""),
        database=os.environ.get("HYDRADB_DATABASE", "default"),
        enable_summary=True,
        enable_similarity_search=False,
    )


@pytest.mark.asyncio
async def test_hydradb_graphrag_ingest_and_retrieve(tmp_path):
    if os.getenv("HYDRADB_ALLOW_TRUNCATE", "").lower() != "true":
        pytest.skip("HYDRADB_ALLOW_TRUNCATE=true is required before truncation")

    config = _graph_config()
    store = GraphStoreFactory.create(
        "hydradb",
        graph_store_configure=lambda cfg: setattr(cfg, "name", _SPACE),
        graph_config=config.to_dict(),
    )
    assert store.get_config().get_type_value() == "hydradb"

    kg = CommunitySummaryKnowledgeGraph(
        config=config,
        name=_SPACE,
        llm_client=_StubLLM(),
        llm_model="stub",
        embedding_fn=_StubEmbeddings(),
        vector_store_config=ChromaVectorConfig(persist_path=str(tmp_path / "chroma")),
        kg_document_graph_enabled=True,
        kg_triplet_graph_enabled=True,
    )
    kg._graph_store_adapter.truncate()
    try:
        knowledge = KnowledgeFactory.from_file_path(str(_DOC))
        assembler = await EmbeddingAssembler.aload_from_knowledge(
            knowledge=knowledge,
            chunk_parameters=ChunkParameters(chunk_strategy="CHUNK_BY_MARKDOWN_HEADER"),
            index_store=kg,
        )
        chunk_ids = await assembler.apersist()
        assert chunk_ids

        graph = kg.query_graph(limit=50)
        vids = {vertex.vid for vertex in graph.vertices()}
        assert {"HydraDB", "DB-GPT", "Bolt"} <= vids
        contents = " ".join(
            vertex.get_prop("content") or "" for vertex in graph.vertices()
        )
        assert "Bolt" in contents

        chunks = await kg.asimilar_search_with_scores(
            _QUESTION, topk=5, score_threshold=0.0
        )
        assert chunks
        retrieved = chunks[0].content
        print("QUESTION:", _QUESTION)
        print(retrieved)
        assert "HydraDB" in retrieved
        assert "DB-GPT" in retrieved
        assert "Bolt" in retrieved
        assert "[Knowledge Graph]" in retrieved
        assert "[Original Text From RAG]" in retrieved
        assert "queries HydraDB over Bolt" in retrieved
    finally:
        kg._graph_store_adapter.truncate()
        kg._graph_store.conn.close()
        store.conn.close()
