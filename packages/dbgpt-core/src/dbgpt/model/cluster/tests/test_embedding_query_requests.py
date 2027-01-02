import asyncio

from dbgpt.model.cluster.base import EmbeddingsRequest
from dbgpt.model.cluster.embedding.remote_embedding import RemoteEmbeddings
from dbgpt.model.cluster.worker.embedding_worker import EmbeddingsModelWorker


class FakeWorkerManager:
    def __init__(self):
        self.params = []

    def sync_embeddings(self, params):
        self.params.append(params)
        return [[0.0] for _ in params["input"]]

    async def embeddings(self, params):
        return self.sync_embeddings(params)


class FakeEmbeddings:
    def embed_documents(self, texts):
        return [[0.0] for _ in texts]

    def embed_query(self, text):
        return [1.0]


def test_remote_query_requests_are_marked_as_queries():
    worker_manager = FakeWorkerManager()
    embeddings = RemoteEmbeddings("Qwen/Qwen3-Embedding-0.6B", worker_manager)

    embeddings.embed_query("orders by month")
    asyncio.run(embeddings.aembed_query("orders by month"))
    embeddings.embed_documents(["a table description"])

    assert [params.get("is_query") for params in worker_manager.params] == [
        True,
        True,
        None,
    ]


def test_worker_embeds_query_requests_as_queries():
    worker = EmbeddingsModelWorker()
    worker._embeddings_impl = FakeEmbeddings()

    query_params = {"model": "m", "input": ["a", "b"], "is_query": True}
    document_params = {"model": "m", "input": ["a", "b"]}

    assert worker.embeddings(query_params) == [[1.0], [1.0]]
    assert worker.embeddings(document_params) == [[0.0], [0.0]]


def test_worker_api_request_keeps_the_query_flag():
    request = EmbeddingsRequest(model="m", input=["a"], is_query=True)

    assert request.dict(exclude_none=True)["is_query"] is True
