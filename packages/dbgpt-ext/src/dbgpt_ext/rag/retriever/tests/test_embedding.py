from unittest.mock import AsyncMock, MagicMock

import pytest

from dbgpt.core import Chunk
from dbgpt.rag.retriever.embedding import EmbeddingRetriever


@pytest.fixture
def top_k():
    return 4


@pytest.fixture
def query():
    return "test query"


@pytest.fixture
def mock_vector_store_connector():
    return MagicMock()


@pytest.fixture
def embedding_retriever(top_k, mock_vector_store_connector):
    return EmbeddingRetriever(
        top_k=top_k,
        query_rewrite=None,
        index_store=mock_vector_store_connector,
    )


def test_retrieve(query, top_k, mock_vector_store_connector, embedding_retriever):
    expected_chunks = [Chunk() for _ in range(top_k)]
    mock_vector_store_connector.similar_search.return_value = expected_chunks

    retrieved_chunks = embedding_retriever._retrieve(query)

    assert len(retrieved_chunks) == top_k


@pytest.mark.asyncio
async def test_aretrieve_returns_flat_chunk_list(
    query, top_k, mock_vector_store_connector, embedding_retriever
):
    expected_chunks = [Chunk(content=f"chunk {i}") for i in range(top_k)]

    async def asimilar_search(text, topk, filters=None):
        return expected_chunks

    mock_vector_store_connector.asimilar_search = asimilar_search

    retrieved_chunks = await embedding_retriever.aretrieve(query)

    assert retrieved_chunks == expected_chunks


@pytest.mark.asyncio
async def test_aretrieve_with_query_rewrite_returns_flat_chunk_list(
    query, top_k, mock_vector_store_connector
):
    original_chunks = [Chunk(content="original")]
    rewritten_chunks = [Chunk(content="rewritten")]

    async def asimilar_search(text, topk, filters=None):
        return original_chunks if text == query else rewritten_chunks

    mock_vector_store_connector.asimilar_search = asimilar_search
    query_rewrite = MagicMock()
    query_rewrite.rewrite = AsyncMock(return_value=["rewritten query"])
    retriever = EmbeddingRetriever(
        top_k=top_k,
        query_rewrite=query_rewrite,
        index_store=mock_vector_store_connector,
    )

    retrieved_chunks = await retriever.aretrieve(query)

    assert retrieved_chunks == original_chunks + rewritten_chunks
