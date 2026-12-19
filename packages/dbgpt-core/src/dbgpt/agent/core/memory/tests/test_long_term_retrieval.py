"""Tests for time-weighted long-term memory retrieval."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from dbgpt.agent.core.memory.agent_memory import AgentMemoryFragment
from dbgpt.agent.core.memory.long_term import LongTermMemory
from dbgpt.core import Chunk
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
