from unittest.mock import AsyncMock, Mock, patch

import pytest

from dbgpt.agent.resource import knowledge
from dbgpt.core import Chunk, RerankEmbeddings


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["get_prompt", "get_resources"])
async def test_knowledge_awaits_reranking(method):
    retriever = Mock()
    retriever.aretrieve_with_scores = AsyncMock(
        return_value=[Chunk(content="first"), Chunk(content="second")]
    )
    model = Mock(spec=RerankEmbeddings)
    model.apredict.return_value = [0.1, 0.9]
    model.predict.side_effect = AssertionError("Synchronous reranking blocks the loop")

    with (
        patch.object(knowledge, "CFG") as cfg,
        patch.object(knowledge, "RerankEmbeddingFactory") as factory,
    ):
        config = cfg.SYSTEM_APP.config.configs.get.return_value
        config.models.rerankers = ["test"]
        config.rag.rerank_top_k = 1
        factory.get_instance.return_value.create.return_value = model
        resource = knowledge.RetrieverResource("docs", retriever)

    result = await getattr(resource, method)(question="query")

    model.apredict.assert_awaited_once_with("query", ["first", "second"])
    references = result[-1]["knowledge"][0]["chunks"]
    assert [chunk["content"] for chunk in references] == ["second"]
    assert references[0]["recall_score"] == 0.9
