from unittest.mock import MagicMock

import requests

from dbgpt_ext.rag.embeddings import HipsEmbeddings
from dbgpt_ext.rag.embeddings.hips import HipsEmbeddingDeployModelParameters


def test_deploy_parameters_defaults():
    params = HipsEmbeddingDeployModelParameters(name="qwen3-embedding-8b")
    assert params.provider == "proxy/hips"
    assert params.api_url == "https://ai.hips.com/v1/embeddings"
    assert params.api_key == "${env:HIPS_API_KEY}"
    assert params.real_provider_model_name == "qwen3-embedding-8b"


def test_embed_documents_posts_to_hips():
    session = MagicMock(spec=requests.Session)
    session.headers = {}
    session.post.return_value.status_code = 200
    session.post.return_value.json.return_value = {
        "data": [{"index": 0, "embedding": [0.1, 0.2]}]
    }

    embeddings = HipsEmbeddings(api_key="test-key", session=session)

    assert embeddings.embed_query("hello") == [0.1, 0.2]
    assert session.headers["Authorization"] == "Bearer test-key"
    assert session.post.call_args.args[0] == "https://ai.hips.com/v1/embeddings"
    assert session.post.call_args.kwargs["json"] == {
        "input": ["hello"],
        "model": "qwen3-embedding-8b",
    }
