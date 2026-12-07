import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, Optional, Type, Union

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


_ATLARA_DEFAULT_MODEL = "DeepSeek-V4.1-Flash"
_ATLARA_DEFAULT_API_BASE = "https://api.atlara.ai/v1"

# Context windows from Atlara's public model catalogue
# (https://api.atlara.ai/v1/model-catalogue, no key needed).
_ATLARA_CONTEXT_WINDOWS = {
    "DeepSeek-V4.1-Flash": 1_000_000,
    "NVIDIA-Nemotron-3-Ultra-550B-A55B": 256_000,
    "GLM-5.3": 1_000_000,
    "deepseek/deepseek-v4-pro": 1_048_576,
    "moonshotai/kimi-k3.1-pro": 1_048_576,
    "qwen3.5:122b": 262_144,
    "gemma4:26b": 262_144,
    "meta-llama/llama-4-maverick": 1_048_576,
}


@auto_register_resource(
    label=_("Atlara Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Atlara proxy LLM configuration."),
    documentation_url="https://cloud.atlara.ai/docs",
    show_in_ui=False,
)
@dataclass
class AtlaraDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Atlara."""

    provider: str = "proxy/atlara"

    api_base: Optional[str] = field(
        default="${env:ATLARA_API_BASE:-https://api.atlara.ai/v1}",
        metadata={"help": _("The base url of the Atlara API.")},
    )

    api_key: Optional[str] = field(
        default="${env:ATLARA_API_KEY}",
        metadata={"help": _("The API key of the Atlara API."), "tags": "privacy"},
    )


async def atlara_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: AtlaraLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class AtlaraLLMClient(OpenAILLMClient):
    """Atlara LLM Client using OpenAI-compatible endpoints.

    Atlara is a local-first, OpenAI-compatible AI API: the Atlara desktop app runs
    open models on your own computer, and https://api.atlara.ai/v1 serves them in
    the cloud. Model ids are used as listed in Atlara's catalogue, for example
    ``DeepSeek-V4.1-Flash`` or ``moonshotai/kimi-k3.1-pro``. ``auto`` lets Atlara
    pick a model for each request.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _ATLARA_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = api_base or os.getenv("ATLARA_API_BASE") or _ATLARA_DEFAULT_API_BASE
        api_key = api_key or os.getenv("ATLARA_API_KEY")
        model = model or _ATLARA_DEFAULT_MODEL
        # Advertise the model actually in use unless the caller names an alias.
        model_alias = model_alias or model
        if not context_length:
            context_length = _ATLARA_CONTEXT_WINDOWS.get(model, 128 * 1024)

        if not api_key:
            raise ValueError(
                "Atlara API key is required, please set 'ATLARA_API_KEY' "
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
            model = _ATLARA_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[AtlaraDeployModelParameters]:
        return AtlaraDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return atlara_generate_stream


register_proxy_model_adapter(
    AtlaraLLMClient,
    supported_models=[
        ModelMetadata(
            model=["DeepSeek-V4.1-Flash", "GLM-5.3"],
            context_length=1_000_000,
            max_output_length=32_768,
            description="DeepSeek V4.1 Flash and GLM 5.3 via Atlara",
            link="https://api.atlara.ai/v1/model-catalogue",
            function_calling=True,
        ),
        ModelMetadata(
            model=[
                "deepseek/deepseek-v4-pro",
                "moonshotai/kimi-k3.1-pro",
                "meta-llama/llama-4-maverick",
            ],
            context_length=1_048_576,
            max_output_length=32_768,
            description=(
                "DeepSeek V4 Pro, Kimi K3.1 Pro and Llama 4 Maverick via Atlara"
            ),
            link="https://api.atlara.ai/v1/model-catalogue",
            function_calling=True,
        ),
        ModelMetadata(
            model=["qwen3.5:122b", "gemma4:26b"],
            context_length=262_144,
            max_output_length=32_768,
            description="Qwen3.5 122B and Gemma 4 26B via Atlara",
            link="https://api.atlara.ai/v1/model-catalogue",
            function_calling=True,
        ),
        ModelMetadata(
            model=["NVIDIA-Nemotron-3-Ultra-550B-A55B"],
            context_length=256_000,
            max_output_length=32_768,
            description="NVIDIA Nemotron 3 Ultra via Atlara",
            link="https://api.atlara.ai/v1/model-catalogue",
            function_calling=True,
        ),
    ],
)
