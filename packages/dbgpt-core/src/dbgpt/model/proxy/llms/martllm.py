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


_MARTLLM_DEFAULT_MODEL = "deepseek/deepseek-v4-flash"


@auto_register_resource(
    label=_("MartLLM Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("MartLLM proxy LLM configuration."),
    documentation_url="https://martllm.com/docs/quickstart",
    show_in_ui=False,
)
@dataclass
class MartLLMDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for MartLLM."""

    provider: str = "proxy/martllm"

    api_base: Optional[str] = field(
        default="${env:MARTLLM_API_BASE:-https://api.martllm.com/v1}",
        metadata={"help": _("The base url of the MartLLM API.")},
    )

    api_key: Optional[str] = field(
        default="${env:MARTLLM_API_KEY}",
        metadata={"help": _("The API key of the MartLLM API."), "tags": "privacy"},
    )


async def martllm_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: MartLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class MartLLMClient(OpenAILLMClient):
    """MartLLM LLM Client using OpenAI-compatible endpoints.

    MartLLM serves chat models from Anthropic, Google, DeepSeek, Qwen, Z.ai and
    others behind one OpenAI compatible endpoint and one prepaid API key. Model
    ids keep their vendor prefix, for example ``deepseek/deepseek-v4-flash`` or
    ``anthropic/claude-sonnet-4.6``; the live list is at
    https://api.martllm.com/v1/models.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _MARTLLM_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        # Resolve "${env:...}" templates first: the deploy defaults are templates,
        # and an unset variable must fall back to MartLLM's own base url and key,
        # never to OPENAI_API_BASE / OPENAI_API_KEY in the SDK builder (which would
        # send a MartLLM key to another gateway, or another key to MartLLM).
        api_base = (
            self._resolve_env_vars(api_base)
            or os.getenv("MARTLLM_API_BASE")
            or "https://api.martllm.com/v1"
        )
        api_key = self._resolve_env_vars(api_key) or os.getenv("MARTLLM_API_KEY")
        model = model or _MARTLLM_DEFAULT_MODEL
        model_alias = model_alias or model
        # MartLLM is never an Azure endpoint, so the type is fixed: an explicit
        # "azure" (or OPENAI_API_TYPE=azure from another integration in the same
        # process) would select AsyncAzureOpenAI and Azure request handling.
        api_type = "open_ai"
        # The parent labels any truthy window "adapter_metadata"; when the 128K
        # value is our own default, say so (budget logic keeps any source but
        # "fallback", so the window is still used).
        default_window = not context_length
        if default_window:
            context_length = 128 * 1024

        if not api_key:
            raise ValueError(
                "MartLLM API key is required, please set 'MARTLLM_API_KEY' "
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
        if default_window:
            self._context_length_source = "provider_default"

    @property
    def default_model(self) -> str:
        model = self._model
        if not model:
            model = _MARTLLM_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[MartLLMDeployModelParameters]:
        return MartLLMDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return martllm_generate_stream


register_proxy_model_adapter(
    MartLLMClient,
    supported_models=[
        ModelMetadata(
            model=["anthropic/claude-opus-4.8"],
            context_length=1_000_000,
            max_output_length=128_000,
            description="Anthropic Claude Opus via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["anthropic/claude-sonnet-4.6"],
            context_length=1_000_000,
            max_output_length=64_000,
            description="Anthropic Claude Sonnet via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["anthropic/claude-haiku-4.5"],
            context_length=200_000,
            max_output_length=64_000,
            description="Anthropic Claude Haiku via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["deepseek/deepseek-v4-flash", "deepseek/deepseek-v4-pro"],
            context_length=1_000_000,
            max_output_length=128_000,
            description="DeepSeek models via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["deepseek/deepseek-v4.1-flash"],
            context_length=1_048_576,
            max_output_length=384_000,
            description="DeepSeek V4.1 Flash via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["google/gemini-3.5-flash"],
            context_length=1_048_576,
            max_output_length=65_536,
            description="Google Gemini Flash via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["qwen/qwen3.7-max"],
            context_length=256_000,
            max_output_length=32_768,
            description="Qwen Max via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["qwen/qwen3.7-flash"],
            context_length=1_000_000,
            max_output_length=65_536,
            description="Qwen Flash via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["z-ai/glm-5.2"],
            context_length=1_048_576,
            max_output_length=131_072,
            description="GLM-5.2 via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["z-ai/glm-4.7"],
            context_length=128_000,
            max_output_length=32_768,
            description="GLM-4.7 via MartLLM",
            link="https://martllm.com/models",
            function_calling=True,
        ),
    ],
)
