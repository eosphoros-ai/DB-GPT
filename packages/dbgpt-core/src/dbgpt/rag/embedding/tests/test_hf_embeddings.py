import sys
import types

import numpy as np
import pytest

from dbgpt.rag.embedding.embeddings import (
    DEFAULT_QUERY_BGE_INSTRUCTION_EN,
    DEFAULT_QUERY_BGE_INSTRUCTION_ZH,
    HFEmbeddingDeployModelParameters,
    HuggingFaceBgeEmbeddings,
    HuggingFaceEmbeddings,
)

# config_sentence_transformers.json of Qwen/Qwen3-Embedding-0.6B
QWEN3_PROMPTS = {
    "query": "Instruct: Given a web search query, retrieve relevant passages that "
    "answer the query\nQuery:",
    "document": "",
}


class FakeSentenceTransformer:
    """Records the texts that reach the model, prompts included."""

    prompts = {}

    def __init__(self, model_name_or_path=None, cache_folder=None, **kwargs):
        self.encoded = []
        self.pooled = []
        self.prompts = {**self.prompts, **kwargs.get("prompts", {})}
        self.default_prompt_name = kwargs.get("default_prompt_name")

    def start_multi_process_pool(self):
        return "pool"

    @staticmethod
    def stop_multi_process_pool(pool):
        pass

    def encode_multi_process(self, sentences, pool, prompt_name=None, **kwargs):
        self.pooled.append(prompt_name)
        return self.encode(sentences, prompt_name=prompt_name, **kwargs)

    def encode(self, sentences, prompt_name=None, prompt=None, **kwargs):
        if prompt_name is None:
            prompt_name = self.default_prompt_name
        if prompt is None and prompt_name is not None:
            prompt = self.prompts[prompt_name]
        single = isinstance(sentences, str)
        batch = [sentences] if single else sentences
        self.encoded.extend((prompt or "") + sentence for sentence in batch)
        return np.zeros(2) if single else np.zeros((len(batch), 2))


@pytest.fixture
def sentence_transformer(monkeypatch):
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = FakeSentenceTransformer
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    monkeypatch.setattr(FakeSentenceTransformer, "prompts", {})
    return FakeSentenceTransformer


def test_query_uses_the_model_query_prompt(sentence_transformer):
    sentence_transformer.prompts = QWEN3_PROMPTS
    embeddings = HuggingFaceEmbeddings(model_name="Qwen/Qwen3-Embedding-0.6B")

    embeddings.embed_query("how much protein should a female eat")
    embeddings.embed_documents(["Protein needs depend on body weight."])

    assert embeddings.client.encoded == [
        QWEN3_PROMPTS["query"] + "how much protein should a female eat",
        "Protein needs depend on body weight.",
    ]


def test_documents_use_the_model_document_prompt(sentence_transformer):
    sentence_transformer.prompts = {
        "query": "search_query: ",
        "passage": "search_document: ",
    }
    embeddings = HuggingFaceEmbeddings(model_name="nomic-ai/nomic-embed-text-v1.5")

    embeddings.embed_documents(["a doc"])
    embeddings.embed_query("a question")

    assert embeddings.client.encoded == [
        "search_document: a doc",
        "search_query: a question",
    ]


@pytest.mark.parametrize("multi_process", [False, True])
def test_explicit_empty_prompt_disables_fallback(sentence_transformer, multi_process):
    embeddings = HuggingFaceEmbeddings(
        model_kwargs={
            "prompts": {"document": "", "passage": "passage: ", "query": ""},
            "default_prompt_name": "passage",
        },
        multi_process=multi_process,
    )

    embeddings.embed_documents(["a doc"])
    embeddings.embed_query("a question")

    assert embeddings.client.encoded == ["a doc", "a question"]


@pytest.mark.parametrize("default_value", ["", None])
def test_library_placeholder_allows_passage_prompt(sentence_transformer, default_value):
    sentence_transformer.prompts = {"document": default_value, "passage": "passage: "}
    embeddings = HuggingFaceEmbeddings()

    embeddings.embed_documents(["a doc"])

    assert embeddings.client.encoded == ["passage: a doc"]


@pytest.mark.parametrize("query", [False, True])
def test_unknown_prompt_rejected_before_starting_pool(
    sentence_transformer, monkeypatch, query
):
    def unexpected_pool(self):
        pytest.fail("invalid prompt reached the pool")

    monkeypatch.setattr(
        sentence_transformer, "start_multi_process_pool", unexpected_pool
    )
    embeddings = HuggingFaceEmbeddings(
        multi_process=True, encode_kwargs={"prompt_name": "missing"}
    )

    with pytest.raises(ValueError, match="missing"):
        if query:
            embeddings.embed_query("a question")
        else:
            embeddings.embed_documents(["a doc"])


def test_explicit_prompt_overrides_unknown_name_in_pool(sentence_transformer):
    embeddings = HuggingFaceEmbeddings(
        multi_process=True, encode_kwargs={"prompt_name": "missing", "prompt": ""}
    )

    embeddings.embed_documents(["a doc"])

    assert embeddings.client.encoded == ["a doc"]


def test_encoding_failure_still_stops_pool(sentence_transformer, monkeypatch):
    def fail_encode(*args, **kwargs):
        raise RuntimeError("encoding failed")

    stopped = []
    monkeypatch.setattr(sentence_transformer, "encode_multi_process", fail_encode)
    monkeypatch.setattr(sentence_transformer, "stop_multi_process_pool", stopped.append)
    embeddings = HuggingFaceEmbeddings(multi_process=True)

    with pytest.raises(RuntimeError, match="encoding failed"):
        embeddings.embed_query("a question")

    assert stopped == ["pool"]


def test_multi_process_queries_use_the_pool_and_the_query_prompt(
    sentence_transformer,
):
    sentence_transformer.prompts = QWEN3_PROMPTS
    embeddings = HuggingFaceEmbeddings(
        model_name="Qwen/Qwen3-Embedding-0.6B", multi_process=True
    )

    embeddings.embed_documents(["Protein needs depend on body weight."])
    embeddings.embed_query("how much protein should a female eat")

    assert embeddings.client.pooled == [None, "query"]
    assert embeddings.client.encoded[-1] == (
        QWEN3_PROMPTS["query"] + "how much protein should a female eat"
    )


def test_models_without_prompts_are_unchanged(sentence_transformer):
    embeddings = HuggingFaceEmbeddings(model_name="thenlper/gte-large")

    embeddings.embed_query("a question")
    embeddings.embed_documents(["a doc"])

    assert embeddings.client.encoded == ["a question", "a doc"]


@pytest.mark.parametrize("multi_process", [False, True])
def test_prompt_in_encode_kwargs_takes_precedence(sentence_transformer, multi_process):
    sentence_transformer.prompts = QWEN3_PROMPTS
    embeddings = HuggingFaceEmbeddings(
        model_name="Qwen/Qwen3-Embedding-0.6B",
        encode_kwargs={"prompt": "Instruct: Find SQL tables\nQuery:"},
        multi_process=multi_process,
    )

    embeddings.embed_query("orders by month")

    assert embeddings.client.encoded == [
        "Instruct: Find SQL tables\nQuery:orders by month"
    ]


@pytest.mark.parametrize(
    ("model_name", "instruction"),
    [
        ("BAAI/bge-m3", ""),
        ("/data/models/bge-m3", ""),
        ("BAAI/bge-large-zh-v1.5", DEFAULT_QUERY_BGE_INSTRUCTION_ZH),
        ("BAAI/bge-large-en-v1.5", DEFAULT_QUERY_BGE_INSTRUCTION_EN),
    ],
)
def test_bge_query_instruction_follows_the_model_card(
    sentence_transformer, model_name, instruction
):
    parameters = HFEmbeddingDeployModelParameters(name=model_name)
    embeddings = HuggingFaceBgeEmbeddings.from_parameters(parameters)

    embeddings.embed_query("a question")

    assert embeddings.client.encoded == [instruction + "a question"]


def test_bge_keeps_a_configured_instruction_for_chinese_models(sentence_transformer):
    parameters = HFEmbeddingDeployModelParameters(
        name="BAAI/bge-large-zh-v1.5", query_instruction="查询："
    )
    embeddings = HuggingFaceBgeEmbeddings.from_parameters(parameters)

    embeddings.embed_query("上个月的订单")

    assert embeddings.client.encoded == ["查询：上个月的订单"]
