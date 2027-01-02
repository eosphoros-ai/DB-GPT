import sys
import types

import pytest

from dbgpt_ext.rag.embeddings.tongyi import TongYiEmbeddings


class FakeTextEmbedding:
    api_key = None
    calls = []

    @classmethod
    def call(cls, model, input, api_key=None, **kwargs):
        cls.calls.append({"model": model, "input": list(input), **kwargs})
        return {
            "output": {
                "embeddings": [
                    {"text_index": i, "embedding": [float(len(text))]}
                    for i, text in enumerate(input)
                ]
            }
        }


@pytest.fixture
def dashscope(monkeypatch):
    module = types.ModuleType("dashscope")
    module.TextEmbedding = FakeTextEmbedding
    monkeypatch.setitem(sys.modules, "dashscope", module)
    monkeypatch.setattr(FakeTextEmbedding, "calls", [])
    return FakeTextEmbedding


def test_query_is_embedded_with_the_query_text_type(dashscope):
    embeddings = TongYiEmbeddings(api_key="test-key", model_name="text-embedding-v4")

    assert embeddings.embed_query("how do I reset my password") == [26.0]
    assert embeddings.embed_documents(["a", "bb"]) == [[1.0], [2.0]]

    assert [call["text_type"] for call in dashscope.calls] == ["query", "document"]
