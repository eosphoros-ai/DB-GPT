"""Tests for the long-term memory."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import pytest

from dbgpt.agent.core.memory.agent_memory import AgentMemoryFragment
from dbgpt.agent.core.memory.long_term import LongTermMemory
from dbgpt.core import Chunk
from dbgpt.storage.vector_store.base import VectorStoreBase, VectorStoreConfig
from dbgpt.storage.vector_store.filters import MetadataFilters


class _FilteringVectorStore(VectorStoreBase):
    """In-memory vector store that applies equality metadata filters."""

    def __init__(self):
        super().__init__()
        self.chunks: Dict[str, Chunk] = {}

    def get_config(self) -> VectorStoreConfig:
        return VectorStoreConfig(name="test")

    def load_document(self, chunks: List[Chunk]) -> List[str]:
        for chunk in chunks:
            self.chunks[chunk.chunk_id] = chunk
        return [chunk.chunk_id for chunk in chunks]

    def similar_search_with_scores(
        self,
        text: str,
        topk: int,
        score_threshold: float,
        filters: Optional[MetadataFilters] = None,
    ) -> List[Chunk]:
        if filters is not None and not filters.filters:
            # Chroma raises on `where={}`, mimic that here
            raise ValueError("Expected where to have exactly one operator, got {}")
        results = []
        for chunk in self.chunks.values():
            if filters and any(
                chunk.metadata.get(f.key) != f.value for f in filters.filters
            ):
                continue
            results.append(Chunk(content=chunk.content, metadata=chunk.metadata))
        return results[:topk]

    def delete_by_ids(self, ids: str) -> List[str]:
        return []

    def truncate(self) -> List[str]:
        return []

    def vector_name_exists(self) -> bool:
        return True

    def delete_vector_name(self, index_name: str):
        self.chunks.clear()


@pytest.mark.asyncio
async def test_fetch_memories_returns_fragments_from_earlier_writes():
    day1 = datetime(2026, 11, 20, 9, 0)
    day2 = day1 + timedelta(days=1)
    with ThreadPoolExecutor() as executor:
        memory = LongTermMemory(executor, _FilteringVectorStore(), now=day2)
        memory.initialize(
            name="assistant",
            real_memory_fragment_class=AgentMemoryFragment,
            session_id="conv_assistant",
        )
        await memory.write_batch(
            [AgentMemoryFragment("The workshop is at Cedar Studio.", importance=4.5)],
            now=day1,
        )
        await memory.write_batch(
            [AgentMemoryFragment("Keep invitations short.", importance=2.0)],
            now=day2,
        )

        fragments = await memory.read("Where is the workshop?")

    observations = sorted(f.raw_observation for f in fragments)
    assert observations == [
        "[0] The workshop is at Cedar Studio.",
        "[1] Keep invitations short.",
    ]
    assert memory._metadata == {"memory_type": "long_term"}


@pytest.mark.asyncio
async def test_fetch_memories_uses_active_session_over_configured_one():
    now = datetime(2026, 11, 20, 9, 0)
    store = _FilteringVectorStore()
    with ThreadPoolExecutor() as executor:
        memory = LongTermMemory(
            executor,
            store,
            now=now,
            metadata={"memory_type": "long_term", "session_id": "configured"},
        )
        memory.initialize(
            name="assistant",
            real_memory_fragment_class=AgentMemoryFragment,
            session_id="active",
        )
        await memory.write_batch(
            [AgentMemoryFragment("The workshop is at Cedar Studio.", importance=4.5)],
            now=now,
        )

        fragments = await memory.read("Where is the workshop?")

    assert [f.raw_observation for f in fragments] == [
        "[0] The workshop is at Cedar Studio."
    ]
    assert [c.metadata["session_id"] for c in store.chunks.values()] == ["active"]


@pytest.mark.asyncio
async def test_fetch_memories_uses_configured_session_without_active_one():
    now = datetime(2026, 11, 20, 9, 0)
    store = _FilteringVectorStore()
    with ThreadPoolExecutor() as executor:
        memory = LongTermMemory(
            executor,
            store,
            now=now,
            metadata={"memory_type": "long_term", "session_id": "configured"},
        )
        memory.initialize(
            name="assistant", real_memory_fragment_class=AgentMemoryFragment
        )
        await memory.write_batch(
            [AgentMemoryFragment("The workshop is at Cedar Studio.", importance=4.5)],
            now=now,
        )

        fragments = await memory.read("Where is the workshop?")

    assert [f.raw_observation for f in fragments] == [
        "[0] The workshop is at Cedar Studio."
    ]
    assert [c.metadata["session_id"] for c in store.chunks.values()] == ["configured"]


@pytest.mark.asyncio
async def test_fetch_memories_without_scalar_filters_skips_empty_filter():
    now = datetime(2026, 11, 20, 9, 0)
    with ThreadPoolExecutor() as executor:
        memory = LongTermMemory(
            executor,
            _FilteringVectorStore(),
            now=now,
            metadata={"tags": ["planning", "events"]},
        )
        memory.initialize(
            name="assistant", real_memory_fragment_class=AgentMemoryFragment
        )
        await memory.write_batch(
            [AgentMemoryFragment("The workshop is at Cedar Studio.", importance=4.5)],
            now=now,
        )

        fragments = await memory.read("Where is the workshop?")

    assert [f.raw_observation for f in fragments] == [
        "[0] The workshop is at Cedar Studio."
    ]
