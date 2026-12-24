import logging
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Type, Union

from dbgpt.core import ModelMetadata
from dbgpt.core.awel.flow import (
    TAGS_ORDER_HIGH,
    ResourceCategory,
    auto_register_resource,
)
from dbgpt.model.proxy.llms.proxy_model import ProxyModel, parse_model_request
from dbgpt.util.i18n_utils import _

from ..base import (
    AsyncGenerateStreamFunction,
    GenerateStreamFunction,
    register_proxy_model_adapter,
)
from .chatgpt import OpenAICompatibleDeployModelParameters, OpenAILLMClient

if TYPE_CHECKING:
    from httpx._types import ProxiesTypes
    from openai import AsyncAzureOpenAI, AsyncOpenAI

    ClientType = Union[AsyncAzureOpenAI, AsyncOpenAI]


logger = logging.getLogger(__name__)

SIDEHOP_API_BASE = "https://api.sidehop.com/v1"
_SIDEHOP_DEFAULT_MODEL = "glm-5.3"
_SIDEHOP_DEFAULT_CONTEXT_LENGTH = 131_072


@auto_register_resource(
    label=_("Sidehop Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Sidehop proxy LLM configuration."),
    documentation_url="https://sidehop.com/docs/",
    show_in_ui=False,
)
@dataclass
class SidehopDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Sidehop."""

    provider: str = "proxy/sidehop"

    api_base: Optional[str] = field(
        default="${env:SIDEHOP_API_BASE:-https://api.sidehop.com/v1}",
        metadata={"help": _("The base url of the Sidehop API.")},
    )

    api_key: Optional[str] = field(
        default="${env:SIDEHOP_API_KEY}",
        metadata={
            "help": _("The API key of the Sidehop API."),
            "tags": "privacy",
        },
    )


async def sidehop_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: SidehopLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class SidehopLLMClient(OpenAILLMClient):
    """Sidehop LLM client using OpenAI-compatible endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _SIDEHOP_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = api_base or os.getenv("SIDEHOP_API_BASE") or SIDEHOP_API_BASE
        api_key = api_key or os.getenv("SIDEHOP_API_KEY")
        model = model or _SIDEHOP_DEFAULT_MODEL
        model_alias = model_alias or model
        if not context_length:
            context_length = _SIDEHOP_CONTEXT_LENGTHS.get(model)
            if context_length is None:
                context_length = _SIDEHOP_DEFAULT_CONTEXT_LENGTH
                logger.warning(
                    "Sidehop model %s is not in the built-in catalog, using a "
                    "context length of %s. Set context_length to override it.",
                    model,
                    context_length,
                )

        if not api_key:
            raise ValueError(
                "Sidehop API key is required, please set 'SIDEHOP_API_KEY' "
                "in environment or pass it as an argument."
            )

        super().__init__(
            api_key=api_key,
            api_base=api_base,
            api_type=api_type,
            api_version=api_version,
            model=model,
            proxies=proxies,
            timeout=timeout,
            model_alias=model_alias,
            context_length=context_length,
            openai_client=openai_client,
            openai_kwargs=openai_kwargs,
            **kwargs,
        )

    @property
    def default_model(self) -> str:
        model = self._model
        if not model:
            model = _SIDEHOP_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[SidehopDeployModelParameters]:
        return SidehopDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return sidehop_generate_stream


# Chat models listed by GET https://api.sidehop.com/v1/models.
_SIDEHOP_MODELS: List[ModelMetadata] = [
    ModelMetadata(
        model=[
            "deepseek-v4.1-flash-1214",
            "deepseek-v4.1-flash",
            "deepseek-v4.1-flash-1017",
        ],
        context_length=1_048_576,
        description="DeepSeek models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=[
            "kimi-k3.1-pro",
            "kimi-k3",
        ],
        context_length=1_048_576,
        description="Moonshot AI models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["deepseek-v4-pro"],
        context_length=1_000_000,
        description="DeepSeek model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["deepseek-v3.2"],
        context_length=163_840,
        description="DeepSeek model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["glm-5.4"],
        context_length=1_000_000,
        description="Z.ai model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["glm-5.3"],
        context_length=1_048_576,
        description="Z.ai model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["glm-5.3-flash"],
        context_length=262_144,
        description="Z.ai model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["minimax-m3.1-flash"],
        context_length=1_000_000,
        description="MiniMax model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=[
            "muse-ember-1.1",
            "muse-glimmer-1.5",
        ],
        context_length=1_048_576,
        description="Meta models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["mistral-5-flash"],
        context_length=1_048_576,
        description="Mistral AI model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=[
            "gpt-oss-120b",
            "gpt-oss-20b",
        ],
        context_length=131_072,
        description="OpenAI models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["qwen3.5-9b"],
        context_length=262_144,
        description="Alibaba model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["qwen3-235b-a22b-2507"],
        context_length=131_072,
        description="Alibaba model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["qwen4-35b-a3b"],
        context_length=1_048_576,
        description="Alibaba model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=[
            "gemma-4-31b",
            "gemma-4-26b-a4b",
        ],
        context_length=262_144,
        description="Google models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["deepseek-v4.1-flash-uncensored"],
        context_length=1_048_576,
        description="Uncensored DeepSeek model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["glm-5.3-flash-uncensored"],
        context_length=262_144,
        description="Uncensored Z.ai model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=[
            "abliterated-large-flash-v2",
            "abliterated-large-v2",
            "abliterated-large-flash",
        ],
        context_length=1_000_000,
        description="Uncensored Abliteration AI models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=[
            "deepseek-v4.1-flash-1017-uncensored",
            "deepseek-v4.1-flash-1214-uncensored",
        ],
        context_length=1_000_000,
        description="Uncensored DeepSeek models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["qwen3.6-plus-uncensored"],
        context_length=1_000_000,
        description="Uncensored Alibaba model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=["gemma-4-26b-a4b-uncensored"],
        context_length=262_144,
        description="Uncensored Google model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=False,
    ),
    ModelMetadata(
        model=["glm-4.7-flash-heretic"],
        context_length=200_000,
        description="Uncensored Z.ai model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
    ModelMetadata(
        model=[
            "venice-uncensored-1.2",
            "venice-uncensored-role-play",
        ],
        context_length=128_000,
        description="Uncensored Venice models via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=False,
    ),
    ModelMetadata(
        model=["kimi-k3.1-pro-abliterated"],
        context_length=1_048_576,
        description="Uncensored Moonshot AI model via Sidehop",
        link="https://sidehop.com/models/",
        function_calling=True,
    ),
]

_SIDEHOP_CONTEXT_LENGTHS: Dict[str, int] = {
    name: metadata.context_length
    for metadata in _SIDEHOP_MODELS
    for name in (
        metadata.model if isinstance(metadata.model, list) else [metadata.model]
    )
}


register_proxy_model_adapter(
    SidehopLLMClient,
    supported_models=_SIDEHOP_MODELS,
)
