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


_MORSE_DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"


@auto_register_resource(
    label=_("Morse Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Morse proxy LLM configuration."),
    documentation_url="https://trymorse.ai/inference/docs",
    show_in_ui=False,
)
@dataclass
class MorseDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Morse."""

    provider: str = "proxy/morse"

    api_base: Optional[str] = field(
        default="${env:MORSE_API_BASE:-https://inference.trymorse.ai/v1}",
        metadata={"help": _("The base url of the Morse API.")},
    )

    api_key: Optional[str] = field(
        default="${env:MORSE_API_KEY}",
        metadata={"help": _("The API key of the Morse API."), "tags": "privacy"},
    )


async def morse_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: MorseLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class MorseLLMClient(OpenAILLMClient):
    """Morse LLM Client using OpenAI-compatible endpoints.

    Morse serves open-weight models (DeepSeek, GLM, Qwen, Kimi and others)
    behind a single OpenAI compatible endpoint and API key, with zero data
    retention on every model. Model ids keep their lab prefix, for example
    ``deepseek/deepseek-v4.1-flash``, ``z-ai/glm-5.3`` or
    ``qwen/qwen3.6-35b-a3b``.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _MORSE_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = _MORSE_DEFAULT_MODEL,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = (
            api_base
            or os.getenv("MORSE_API_BASE")
            or "https://inference.trymorse.ai/v1"
        )
        api_key = api_key or os.getenv("MORSE_API_KEY")
        model = model or _MORSE_DEFAULT_MODEL
        if not context_length:
            context_length = 128 * 1024

        if not api_key:
            raise ValueError(
                "Morse API key is required, please set 'MORSE_API_KEY' "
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
            model = _MORSE_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[MorseDeployModelParameters]:
        return MorseDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return morse_generate_stream


register_proxy_model_adapter(
    MorseLLMClient,
    supported_models=[
        ModelMetadata(
            model=["deepseek/deepseek-v4.1-flash", "deepseek/deepseek-v4-pro"],
            context_length=1_048_576,
            max_output_length=393_216,
            description="DeepSeek V4 family models via Morse",
            link="https://trymorse.ai/inference/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["z-ai/glm-5.3"],
            context_length=1_048_576,
            max_output_length=131_072,
            description="GLM models via Morse",
            link="https://trymorse.ai/inference/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["qwen/qwen3.6-35b-a3b", "qwen/qwen3-coder"],
            context_length=262_144,
            max_output_length=65_536,
            description="Qwen models via Morse",
            link="https://trymorse.ai/inference/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["moonshotai/kimi-k3.1-pro"],
            context_length=1_048_576,
            max_output_length=262_144,
            description="Kimi models via Morse",
            link="https://trymorse.ai/inference/models",
            function_calling=True,
        ),
    ],
)
