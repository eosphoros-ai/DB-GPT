"""Tests for the LLM-as-judge answer metric with a stubbed judge model."""

from typing import Callable, List, Union

import pytest

from dbgpt.core.interface.evaluation import EvaluationResult, FunctionMetric
from dbgpt.core.interface.llm import ModelMetadata, ModelOutput, ModelRequest
from dbgpt.rag.evaluation.answer import AnswerEvaluatorOperator, AnswerRelevancyMetric

TEMPLATE = "QUESTION<{query}>\nCONTEXT<{context}>\nANSWER<{answer}>"


class StubJudge:
    """LLM client that answers every request with a fixed or computed reply."""

    def __init__(
        self, reply: Union[str, Callable[[str], str]], success: bool = True
    ) -> None:
        self._reply = reply
        self._success = success
        self.prompts: List[str] = []

    async def models(self):
        return [ModelMetadata(model="stub-judge")]

    async def generate(self, request: ModelRequest) -> ModelOutput:
        prompt = request.messages[-1].content
        self.prompts.append(prompt)
        text = self._reply(prompt) if callable(self._reply) else self._reply
        return ModelOutput(text=text, error_code=0 if self._success else 1)


async def _judge(reply: str, success: bool = True, **kwargs):
    metric = AnswerRelevancyMetric(StubJudge(reply, success), **kwargs)
    return await metric.compute(
        prediction="Paris", contexts=["Paris is the capital."], query="Capital?"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reply, score, feedback",
    [
        ("4", 4.0, None),
        ("4.0\nClear and correct.", 4.0, "Clear and correct."),
        ("3\\nLiteral backslash-n separator.", 3.0, "Literal backslash-n separator."),
        ("0\nLLM ERROR in the answer.", 0.0, "LLM ERROR in the answer."),
        ("5", 5.0, None),
    ],
)
async def test_valid_reply_is_scored(reply, score, feedback):
    result = await _judge(reply)
    assert result.score == score
    assert result.feedback == feedback
    assert result.passing is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reply",
    ["7", "-1", "5.5", "nan", "inf", "", "Score: 4", "4分", "excellent"],
)
async def test_unusable_reply_is_flagged_not_scored(reply):
    result = await _judge(reply)
    # A reply the metric cannot use must not look like a real score of 0.
    assert result.score is None
    assert result.passing is False
    assert result.feedback


@pytest.mark.asyncio
async def test_failed_judge_request_is_flagged_not_scored():
    result = await _judge("model overloaded", success=False)
    assert result.score is None
    assert result.passing is False
    assert "request llm failed" in result.feedback


@pytest.mark.asyncio
async def test_custom_score_range():
    result = await _judge("8\nGood.", score_range=(1, 10))
    assert result.score == 8.0
    assert result.passing is True
    result = await _judge("0", score_range=(1, 10))
    assert result.score is None
    assert result.passing is False


@pytest.mark.asyncio
async def test_custom_prompt_keeps_its_own_scale():
    # The evaluation service passes the user's prompt, which may use a scale
    # other than 0 to 5; only an explicit score_range limits it.
    result = await _judge("8\nGood.", prompt_template=TEMPLATE)
    assert result.score == 8.0
    assert result.passing is True
    result = await _judge("nan", prompt_template=TEMPLATE)
    assert result.score is None
    assert result.passing is False


@pytest.mark.asyncio
@pytest.mark.parametrize("prompt_template", [None, ""])
async def test_built_in_prompt_always_checks_its_range(prompt_template):
    # An empty template also selects the built-in 0 to 5 prompt.
    result = await _judge("7", prompt_template=prompt_template)
    assert result.score is None
    assert result.passing is False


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
async def test_operator_runs_a_function_metric():
    operator = AnswerEvaluatorOperator(evaluation_metrics=[AnyMatchMetric()])
    [result] = await operator._do_evaluation("Capital?", "Paris", ["Paris"])
    assert result.score == 1.0


def _grade_by_answer(prompt: str) -> str:
    """Judge stub: full marks only when the answer slot holds the right fact."""
    answer = prompt.split("ANSWER<", 1)[1]
    return "5\nCorrect." if answer.startswith("Paris") else "1\nWrong."


async def _evaluate(prediction: str, judge: StubJudge):
    metric = AnswerRelevancyMetric(judge, prompt_template=TEMPLATE)
    operator = AnswerEvaluatorOperator(evaluation_metrics=[metric])
    return await operator._do_evaluation(
        "What is the capital of France?", prediction, "Paris is the capital."
    )


@pytest.mark.asyncio
async def test_operator_fills_each_prompt_slot_with_the_matching_field():
    judge = StubJudge("4")
    [result] = await _evaluate("Paris", judge)
    assert judge.prompts == [
        "QUESTION<What is the capital of France?>\n"
        "CONTEXT<['Paris is the capital.']>\n"
        "ANSWER<Paris>"
    ]
    assert result.query == "What is the capital of France?"
    assert result.prediction == "Paris"


@pytest.mark.asyncio
async def test_wrong_answer_scores_below_right_answer():
    [right] = await _evaluate("Paris", StubJudge(_grade_by_answer))
    [wrong] = await _evaluate("Lyon", StubJudge(_grade_by_answer))
    assert right.score == 5.0
    assert wrong.score == 1.0
