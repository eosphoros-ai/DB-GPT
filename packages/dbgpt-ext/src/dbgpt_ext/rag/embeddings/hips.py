"""HIPS embeddings for RAG."""

from dataclasses import dataclass, field
from typing import Optional, Type

from dbgpt._private.pydantic import Field
from dbgpt.core import EmbeddingModelMetadata
from dbgpt.model.adapter.base import register_embedding_adapter
from dbgpt.rag.embedding.embeddings import (
    OpenAPIEmbeddingDeployModelParameters,
    OpenAPIEmbeddings,
)
from dbgpt.util.i18n_utils import _

HIPS_EMBEDDINGS_URL = "https://ai.hips.com/v1/embeddings"
_HIPS_DEFAULT_EMBEDDING_MODEL = "qwen3-embedding-8b"


@dataclass
class HipsEmbeddingDeployModelParameters(OpenAPIEmbeddingDeployModelParameters):
    """HIPS embeddings deploy model parameters."""

    provider: str = "proxy/hips"

    api_url: str = field(
        default=HIPS_EMBEDDINGS_URL,
        metadata={"help": _("The URL of the embeddings API.")},
    )
    api_key: Optional[str] = field(
        default="${env:HIPS_API_KEY}",
        metadata={"help": _("The API key for the embeddings API.")},
    )


class HipsEmbeddings(OpenAPIEmbeddings):
    """HIPS embeddings, served by the OpenAI-compatible embeddings endpoint."""

    api_url: str = Field(
        default=HIPS_EMBEDDINGS_URL, description="The URL of the embeddings API."
    )
    model_name: str = Field(
        default=_HIPS_DEFAULT_EMBEDDING_MODEL,
        description="The name of the model to use.",
    )

    @classmethod
    def param_class(cls) -> Type[HipsEmbeddingDeployModelParameters]:
        return HipsEmbeddingDeployModelParameters


register_embedding_adapter(
    HipsEmbeddings,
    supported_models=[
        EmbeddingModelMetadata(
            model=["qwen3-embedding-8b"],
            dimension=4096,
            context_length=32768,
            description=_("Qwen3 Embedding 8B on HIPS."),
            link="https://hips.com/inference/models",
        ),
        EmbeddingModelMetadata(
            model=["qwen3-embedding-0.6b"],
            dimension=1024,
            context_length=32767,
            description=_("Qwen3 Embedding 0.6B on HIPS."),
            link="https://hips.com/inference/models",
        ),
    ],
)
