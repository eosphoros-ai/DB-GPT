"""Tests for time-weighted long-term memory retrieval."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest

from dbgpt.agent.core.memory.agent_memory import AgentMemoryFragment
from dbgpt.agent.core.memory.long_term import LongTermMemory
from dbgpt.core import Chunk
from dbgpt.rag.retriever.time_weighted import DocumentStorage
from dbgpt.storage.vector_store.base import VectorStoreBase


@pytest.mark.asyncio
@pytest.mark.parametrize("tz", [None, timezone.utc])
async def test_fetch_memories_uses_the_requested_time_for_one_read(tz):
    """Recency fades with time, while importance and similarity stay constant."""
    start = datetime(2025, 1, 10, 12, tzinfo=tz)
    chunks = [
        Chunk(
            content=content,
            score=0.5,
            metadata={
                "importance": importance,
                "last_accessed_at": (start - timedelta(hours=age)).timestamp(),
            },
        )
        for content, importance, age in [("recent", 0.05, 0), ("important", 0.35, 100)]
    ]
    store = Mock(spec=VectorStoreBase)
    store.similar_search_with_scores.side_effect = lambda *a, **kw: deepcopy(chunks)
    with ThreadPoolExecutor() as executor:
        memory = LongTermMemory(executor, store, now=start)
        memory.initialize(real_memory_fragment_class=AgentMemoryFragment)

        later = await memory.fetch_memories("event", now=start + timedelta(hours=200))
        default = await memory.fetch_memories("event")

    assert [m.raw_observation for m in later] == ["important", "recent"]
    assert [m.raw_observation for m in default] == ["recent", "important"]


@pytest.mark.asyncio
@pytest.mark.parametrize("buffered", [False, True])
async def test_fetch_memories_ranks_by_elapsed_time_across_a_dst_fold(buffered):
    """An access at the first 01:45 precedes a read at the second 01:30."""
    zone = ZoneInfo("America/New_York")
    earlier = datetime(2025, 11, 2, 1, 45, tzinfo=zone, fold=0)
    now = datetime(2025, 11, 2, 1, 30, tzinfo=zone, fold=1)
    store = Mock(spec=VectorStoreBase)
    chunks = [
        Chunk(
            content=content,
            score=0.5,
            metadata={
                "importance": 0.1,
                "buffer_idx": idx,
                "last_accessed_at": accessed if buffered else accessed.timestamp(),
            },
        )
        for idx, (content, accessed) in enumerate([("older", earlier), ("recent", now)])
    ]
    with ThreadPoolExecutor() as executor:
        memory = LongTermMemory(executor, store, now=now)
        memory.initialize(real_memory_fragment_class=AgentMemoryFragment)
        store.similar_search_with_scores.return_value = chunks
        if buffered:
            storage = Mock(spec=DocumentStorage)
            storage.get_all_documents.return_value = chunks
            memory.memory_retriever.set_external_storage(storage)
        rows = await memory.fetch_memories("event", now=now)

    assert [m.raw_observation for m in rows] == ["recent", "older"]


@pytest.mark.asyncio
@pytest.mark.parametrize("stamp", ["missing", "created_at", "last_accessed_at"])
async def test_scoring_override_does_not_change_buffered_access_clock(stamp):
    """One aware read must leave the stream usable with its naive default clock."""
    start = datetime(2025, 1, 10, 12)
    metadata: dict[str, object] = {"buffer_idx": 0, "importance": 0.1}
    if stamp == "created_at":
        metadata[stamp] = start
    elif stamp == "last_accessed_at":
        metadata[stamp] = start.timestamp()
    storage = Mock(spec=DocumentStorage)
    storage.get_all_documents.return_value = [Chunk(content="event", metadata=metadata)]
    store = Mock(spec=VectorStoreBase)
    store.similar_search_with_scores.return_value = []
    with ThreadPoolExecutor() as executor:
        memory = LongTermMemory(executor, store, now=start)
        memory.initialize(real_memory_fragment_class=AgentMemoryFragment)
        memory.memory_retriever.set_external_storage(storage)

        later = (start + timedelta(hours=1)).astimezone(timezone.utc)
        await memory.fetch_memories("event", now=later)
        saved = storage.save_documents.call_args.args[0][0]
        assert saved.metadata["last_accessed_at"] == start
        rows = await memory.fetch_memories("event")

    assert [m.raw_observation for m in rows] == ["event"]
