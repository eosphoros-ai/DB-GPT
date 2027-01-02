"""Tests for LongTermMemory."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
from typing import List, Optional

import pytest

from dbgpt.agent.core.memory.agent_memory import AgentMemoryFragment
from dbgpt.agent.core.memory.long_term import LongTermMemory
from dbgpt.core import Chunk
from dbgpt.storage.vector_store.base import VectorStoreBase, VectorStoreConfig
from dbgpt.storage.vector_store.filters import FilterOperator, MetadataFilters


class _FilteringVectorStore(VectorStoreBase):
    """Keeps chunks in memory and applies EQ metadata filters, as a real store."""

    def __init__(self):
        super().__init__()
        self.chunks: List[Chunk] = []

    def get_config(self) -> VectorStoreConfig:
        return VectorStoreConfig()

    def load_document(self, chunks: List[Chunk]) -> List[str]:
        self.chunks.extend(deepcopy(chunks))
        return [chunk.chunk_id for chunk in chunks]

    async def aload_document(self, chunks: List[Chunk], **kwargs) -> List[str]:
        return self.load_document(chunks)

    def similar_search_with_scores(
        self,
        text,
        topk,
        score_threshold: float,
        filters: Optional[MetadataFilters] = None,
    ) -> List[Chunk]:
        conditions = filters.filters if filters else []
        assert all(f.operator == FilterOperator.EQ for f in conditions)
        found = []
        for chunk in self.chunks:
            if all(chunk.metadata.get(f.key) == f.value for f in conditions):
                found.append(Chunk(content=chunk.content, metadata=chunk.metadata))
                found[-1].score = 1.0
        return found[:topk]

    def similar_search(self, text, topk, filters=None) -> List[Chunk]:
        return self.similar_search_with_scores(text, topk, 0.0, filters)

    def vector_name_exists(self) -> bool:
        return True

    def delete_vector_name(self, vector_name: str):
        self.chunks = []

    def delete_by_ids(self, ids: str) -> List[str]:
        return []

    def truncate(self) -> List[str]:
        self.chunks = []
        return []


def _memory(store: VectorStoreBase, session_id: str) -> LongTermMemory:
    memory: LongTermMemory = LongTermMemory(
        ThreadPoolExecutor(), store, now=datetime(2026, 12, 1)
    )
    memory.initialize(
        real_memory_fragment_class=AgentMemoryFragment, session_id=session_id
    )
    return memory


@pytest.mark.asyncio
async def test_fetch_memories_finds_every_memory_of_the_session():
    # write() used to set each memory's importance and access time on the
    # shared metadata, which fetch_memories() turns into equality filters, so
    # only memories with the last memory's importance and time could be found
    store = _FilteringVectorStore()
    memory = _memory(store, "session-1")
    when = datetime(2026, 12, 1, 9, 0)
    await memory.write(
        AgentMemoryFragment("apple", importance=0.2, last_accessed_time=when)
    )
    await memory.write(
        AgentMemoryFragment("orange", importance=0.8, last_accessed_time=when)
    )

    found = await memory.fetch_memories("apple")

    assert sorted(m.raw_observation.split("] ", 1)[1] for m in found) == [
        "apple",
        "orange",
    ]
    assert sorted(c.metadata["importance"] for c in store.chunks) == [0.2, 0.8]
    # Another session still sees none of them
    assert await _memory(store, "session-2").fetch_memories("apple") == []
