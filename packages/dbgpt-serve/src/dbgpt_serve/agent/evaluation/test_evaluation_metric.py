import asyncio

import pytest

from dbgpt_serve.agent.evaluation.evaluation_metric import IntentMetric


@pytest.mark.parametrize(
    "prediction,contexts,label,score,passing",
    [
        ('{"intent": "book"}', "book", "book", 1, True),
        ('{"intent": "book"}', "notebook", "book", 0, True),
        ('{"intent": "book"}', ["read", "book"], "book", 1, True),
        ("book", "book", "book", 1, True),
        ("book", "read", "book", 0, True),
        ("book", ["read", "book"], "book", 1, True),
        ('"book"', "book", "book", 1, True),
        ('{"intent": "book"}', None, "book", 0, True),
        ("{}", "book", None, 0, False),
        ('{"intent": ""}', "book", "", 0, False),
        ('{"intent": ["book"]}', "book", None, 0, False),
        ("   ", "book", "   ", 0, False),
        (None, None, None, 0, False),
    ],
)
def test_intent_metric(prediction, contexts, label, score, passing):
    result = IntentMetric().sync_compute(prediction, contexts)
    assert result.prediction == label
    assert result.score == score
    assert result.passing is passing


def test_intent_metric_batch_with_plain_text():
    async def evaluate():
        metric = IntentMetric()
        return await asyncio.gather(
            metric.compute("book", "book"),
            metric.compute('{"intent": "read"}', "book"),
        )

    assert [r.score for r in asyncio.run(evaluate())] == [1, 0]
