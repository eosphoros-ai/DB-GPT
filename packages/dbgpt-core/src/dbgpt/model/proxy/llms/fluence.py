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


FLUENCE_API_BASE_URL = "https://api.fluence.cloud/v1"
_FLUENCE_DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"


@auto_register_resource(
    label=_("Fluence Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Fluence proxy LLM configuration."),
    documentation_url="https://inference.fluence.cloud/docs",
    show_in_ui=False,
)
@dataclass
class FluenceDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Fluence."""

    provider: str = "proxy/fluence"

    api_base: Optional[str] = field(
        default="${env:FLUENCE_API_BASE:-https://api.fluence.cloud/v1}",
        metadata={"help": _("The base url of the Fluence API.")},
    )

    api_key: Optional[str] = field(
        default="${env:FLUENCE_API_KEY}",
        metadata={
            "help": _("The API key of the Fluence API."),
            "tags": "privacy",
        },
    )


async def fluence_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: FluenceLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class FluenceLLMClient(OpenAILLMClient):
    """Fluence LLM client using OpenAI-compatible endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _FLUENCE_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = api_base or os.getenv("FLUENCE_API_BASE") or FLUENCE_API_BASE_URL
        api_key = api_key or os.getenv("FLUENCE_API_KEY")
        model = model or _FLUENCE_DEFAULT_MODEL
        model_alias = model_alias or model
        if not context_length:
            lowered = model.lower()
            if "gpt-oss" in lowered:
                context_length = 131_072
            elif "qwen3.8-max" in lowered:
                context_length = 1_000_000
            else:
                context_length = 1_048_576

        if not api_key:
            raise ValueError(
                "Fluence API key is required, please set 'FLUENCE_API_KEY' "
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
            model = _FLUENCE_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[FluenceDeployModelParameters]:
        return FluenceDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return fluence_generate_stream


register_proxy_model_adapter(
    FluenceLLMClient,
    supported_models=[
        ModelMetadata(
            model=["deepseek/deepseek-v4.1-flash"],
            context_length=1_048_576,
            max_output_length=384_000,
            description="DeepSeek V4.1 Flash via Fluence",
            link="https://inference.fluence.cloud/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["deepseek/deepseek-v4-pro"],
            context_length=1_048_576,
            max_output_length=393_216,
            description="DeepSeek V4 Pro via Fluence",
            link="https://inference.fluence.cloud/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["openai/gpt-oss-120b"],
            context_length=131_072,
            max_output_length=131_072,
            description="gpt-oss-120b via Fluence",
            link="https://inference.fluence.cloud/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["qwen/qwen3.8-max"],
            context_length=1_000_000,
            max_output_length=131_072,
            description="Qwen3.8 Max via Fluence",
            link="https://inference.fluence.cloud/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["minimax/minimax-m3.1-flash"],
            context_length=1_048_576,
            max_output_length=524_288,
            description="MiniMax M3.1 Flash via Fluence",
            link="https://inference.fluence.cloud/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["z-ai/glm-5.3-flashx"],
            context_length=1_048_576,
            max_output_length=131_072,
            description="GLM-5.3 FlashX via Fluence",
            link="https://inference.fluence.cloud/models",
            function_calling=True,
        ),
    ],
)
