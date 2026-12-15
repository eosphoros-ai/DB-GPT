"""Tests for AgentEvaluatorOperator with a stubbed judge model."""

from typing import List

import pytest

from dbgpt.core.interface.evaluation import (
    EVALUATE_FILE_COL_PREDICTION,
    EVALUATE_FILE_COL_PREDICTION_COST,
    EvaluationResult,
    FunctionMetric,
    MetricManage,
)
from dbgpt.core.interface.llm import ModelMetadata, ModelOutput, ModelRequest
from dbgpt.rag.evaluation.answer import AnswerRelevancyMetric

from ..evaluation import AgentEvaluatorOperator


class StubJudge:
    def __init__(self) -> None:
        self.prompts: List[str] = []

    async def models(self):
        return [ModelMetadata(model="stub-judge")]

    async def generate(self, request: ModelRequest) -> ModelOutput:
        self.prompts.append(request.messages[-1].content)
        return ModelOutput(text="4\nok", error_code=0)


@pytest.mark.asyncio
async def test_judge_prompt_receives_the_question():
    judge = StubJudge()
    metric = AnswerRelevancyMetric(
        judge, prompt_template="Q<{query}> C<{context}> A<{answer}>"
    )
    operator = AgentEvaluatorOperator(evaluation_metrics=[metric])
    [result] = await operator._do_evaluation(
        "How many orders shipped in May?",
        {EVALUATE_FILE_COL_PREDICTION: "42", EVALUATE_FILE_COL_PREDICTION_COST: 3},
        ["May shipments: 42"],
    )
    assert judge.prompts == [
        "Q<How many orders shipped in May?> C<['May shipments: 42']> A<42>"
    ]
    assert result.score == 4.0
    assert result.query == "How many orders shipped in May?"


class AnyMatchMetric(FunctionMetric):
    """Function metric whose compute names its second parameter ``context``."""

    def __init__(self):
        super().__init__(name="any_match", func=self._match)

    @classmethod
    def name(cls) -> str:
        return cls.__name__

    @staticmethod
    def _match(prediction, context):
        return EvaluationResult(prediction=prediction, score=prediction in context)


@pytest.mark.asyncio
async def test_registered_function_metric_is_scored():
    manager = MetricManage()
    manager.register_metric(AnyMatchMetric)
    metric = manager.get_by_name("AnyMatchMetric")()
    operator = AgentEvaluatorOperator(evaluation_metrics=[metric])
    [result] = await operator._do_evaluation(
        "Capital?",
        {EVALUATE_FILE_COL_PREDICTION: "Paris", EVALUATE_FILE_COL_PREDICTION_COST: 3},
        ["Paris"],
    )
    assert result.score == 1.0
