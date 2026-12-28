"""Tests for retriever evaluation."""

import pytest

from dbgpt.core import Chunk
from dbgpt.core.interface.evaluation import BaseEvaluationResult, EvaluationMetric
from dbgpt.rag.operators.evaluation import RetrieverEvaluatorOperator


class QueryRelevanceMetric(EvaluationMetric):
    def sync_compute(self, prediction, contexts=None, query=None):
        return BaseEvaluationResult(score=float(query == "capital of France?"))


@pytest.mark.asyncio
async def test_retriever_metric_receives_query():
    operator = RetrieverEvaluatorOperator(evaluation_metrics=[QueryRelevanceMetric()])

    results = await operator.combine_function(
        "capital of France?", [Chunk(content="Paris")], ["Paris"]
    )

    assert results[0].score == 1.0
