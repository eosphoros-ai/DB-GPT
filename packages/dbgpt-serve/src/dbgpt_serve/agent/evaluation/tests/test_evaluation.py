"""Tests for AgentEvaluatorOperator with a stubbed judge model."""

from typing import List

import pytest

from dbgpt.core.interface.evaluation import (
    EVALUATE_FILE_COL_PREDICTION,
    EVALUATE_FILE_COL_PREDICTION_COST,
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
