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


GMI_CLOUD_API_BASE = "https://api.gmi-serving.com/v1"
_GMI_CLOUD_DEFAULT_MODEL = "deepseek-ai/DeepSeek-V4-Flash"
_GMI_CLOUD_MODEL_LINK = "https://www.gmicloud.ai/model-library"

_GMI_CLOUD_MODELS: List[ModelMetadata] = [
    ModelMetadata(
        model=["deepseek-ai/DeepSeek-V4-Flash"],
        context_length=1_048_575,
        max_output_length=384_000,
        description="DeepSeek V4 Flash via GMI Cloud",
        link=_GMI_CLOUD_MODEL_LINK,
        function_calling=True,
    ),
    ModelMetadata(
        model=["deepseek-ai/DeepSeek-V4-Pro"],
        context_length=1_048_576,
        max_output_length=384_000,
        description="DeepSeek V4 Pro via GMI Cloud",
        link=_GMI_CLOUD_MODEL_LINK,
        function_calling=True,
    ),
    ModelMetadata(
        model=["Qwen/Qwen3.8-Flash"],
        context_length=1_048_575,
        max_output_length=131_072,
        description="Qwen3.8 Flash via GMI Cloud",
        link=_GMI_CLOUD_MODEL_LINK,
        function_calling=True,
    ),
    ModelMetadata(
        model=["moonshotai/Kimi-K2.6"],
        context_length=65_536,
        max_output_length=65_536,
        description="Kimi K2.6 via GMI Cloud",
        link=_GMI_CLOUD_MODEL_LINK,
        function_calling=True,
    ),
    ModelMetadata(
        model=["zai-org/GLM-5.2-FP8"],
        context_length=1_000_000,
        max_output_length=131_072,
        description="GLM-5.2 (FP8) via GMI Cloud",
        link=_GMI_CLOUD_MODEL_LINK,
        function_calling=True,
    ),
    ModelMetadata(
        model=["MiniMaxAI/MiniMax-M3"],
        context_length=1_048_576,
        max_output_length=524_288,
        description="MiniMax M3 via GMI Cloud",
        link=_GMI_CLOUD_MODEL_LINK,
        function_calling=True,
    ),
]

_GMI_CLOUD_CONTEXT_LENGTHS: Dict[str, int] = {
    name: metadata.context_length
    for metadata in _GMI_CLOUD_MODELS
    for name in metadata.model
    if metadata.context_length
}


@auto_register_resource(
    label=_("GMI Cloud Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("GMI Cloud proxy LLM configuration."),
    documentation_url="https://docs.gmicloud.ai",
    show_in_ui=False,
)
@dataclass
class GMICloudDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for GMI Cloud."""

    provider: str = "proxy/gmicloud"

    api_base: Optional[str] = field(
        default="${env:GMI_API_BASE:-https://api.gmi-serving.com/v1}",
        metadata={"help": _("The base url of the GMI Cloud API.")},
    )

    api_key: Optional[str] = field(
        default="${env:GMI_API_KEY}",
        metadata={
            "help": _("The API key of the GMI Cloud API."),
            "tags": "privacy",
        },
    )


async def gmicloud_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: GMICloudLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class GMICloudLLMClient(OpenAILLMClient):
    """GMI Cloud LLM client using OpenAI-compatible endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _GMI_CLOUD_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = api_base or os.getenv("GMI_API_BASE") or GMI_CLOUD_API_BASE
        api_key = api_key or os.getenv("GMI_API_KEY")
        api_type = api_type or "open_ai"
        model = model or _GMI_CLOUD_DEFAULT_MODEL
        model_alias = model_alias or model
        context_length = context_length or _GMI_CLOUD_CONTEXT_LENGTHS.get(model)

        if not api_key:
            raise ValueError(
                "GMI Cloud API key is required, please set 'GMI_API_KEY' "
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
            model = _GMI_CLOUD_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[GMICloudDeployModelParameters]:
        return GMICloudDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return gmicloud_generate_stream


register_proxy_model_adapter(
    GMICloudLLMClient,
    supported_models=_GMI_CLOUD_MODELS,
)
