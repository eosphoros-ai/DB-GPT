import pytest

from dbgpt.agent.core.memory.agent_memory import AgentMemoryFragment
from dbgpt.agent.core.memory.base import ShortTermMemory


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("buffer_size", "retained_ids", "archived_ids"),
    [(2, [2, 3], [1]), (0, [], [1, 2, 3])],
)
async def test_short_term_memory_returns_only_evicted_fragments(
    buffer_size, retained_ids, archived_ids
):
    memory = ShortTermMemory(buffer_size=buffer_size)
    memory.initialize(
        name="notes",
        session_id="short-term-memory-test",
        real_memory_fragment_class=AgentMemoryFragment,
    )

    archived = []
    for memory_id in (1, 2, 3):
        fragment = AgentMemoryFragment.build_from(
            observation=f"Note {memory_id}", memory_id=memory_id
        )
        discarded = await memory.write(fragment)
        if discarded:
            archived.extend(discarded.discarded_memory_fragments)

    retained = await memory.read("notes")

    assert [fragment.id for fragment in retained] == retained_ids
    assert [fragment.id for fragment in archived] == archived_ids
