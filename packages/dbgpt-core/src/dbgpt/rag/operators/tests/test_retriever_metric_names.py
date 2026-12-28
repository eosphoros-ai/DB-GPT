"""Tests for metric names in retriever evaluation results."""

from typing import List

import pytest

from dbgpt.core import Chunk
from dbgpt.core.interface.evaluation import BaseEvaluationResult, FunctionMetric
from dbgpt.core.interface.operators.retriever import RetrieverOperator
from dbgpt.rag.evaluation.retriever import RetrieverEvaluator, RetrieverMRRMetric


class _FixedRetriever(RetrieverOperator[str, List[Chunk]]):
    def retrieve(self, input_value: str) -> List[Chunk]:
        return [Chunk(content="Berlin"), Chunk(content="Paris")]


@pytest.mark.asyncio
async def test_retriever_reports_function_and_builtin_metric_names():
    def count_hits(prediction, contexts):
        return BaseEvaluationResult(score=sum(text in contexts for text in prediction))

    evaluator = RetrieverEvaluator(operator_cls=_FixedRetriever)
    results = await evaluator.evaluate(
        [{"query": "Capital of France?", "contexts": ["Paris"]}],
        metrics=[FunctionMetric(name="hits", func=count_hits), RetrieverMRRMetric()],
    )

    assert [(result.metric_name, result.score) for result in results[0]] == [
        ("hits", 1.0),
        ("RetrieverMRRMetric", 0.5),
    ]
