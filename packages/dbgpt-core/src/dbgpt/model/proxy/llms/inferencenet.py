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


INFERENCE_NET_API_BASE = "https://api.inference.net/v1"
_INFERENCE_NET_DEFAULT_MODEL = "deepseek-v4.1-flash-1017"


@auto_register_resource(
    label=_("Inference.net Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Inference.net proxy LLM configuration."),
    documentation_url="https://docs.inference.net",
    show_in_ui=False,
)
@dataclass
class InferenceNetDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Inference.net."""

    provider: str = "proxy/inferencenet"

    api_base: Optional[str] = field(
        default="${env:INFERENCE_API_BASE:-https://api.inference.net/v1}",
        metadata={"help": _("The base url of the Inference.net API.")},
    )

    api_key: Optional[str] = field(
        default="${env:INFERENCE_API_KEY}",
        metadata={
            "help": _("The API key of the Inference.net API."),
            "tags": "privacy",
        },
    )


async def inferencenet_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: InferenceNetLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class InferenceNetLLMClient(OpenAILLMClient):
    """Inference.net LLM client using OpenAI-compatible endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _INFERENCE_NET_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = api_base or os.getenv("INFERENCE_API_BASE") or INFERENCE_NET_API_BASE
        api_key = api_key or os.getenv("INFERENCE_API_KEY")
        model = model or _INFERENCE_NET_DEFAULT_MODEL
        model_alias = model_alias or model
        if not context_length:
            lowered = model.lower()
            if "schematron" in lowered:
                context_length = 128_000
            elif "deepseek-v4.1-flash" in lowered:
                context_length = 1_040_000
            else:
                context_length = 1_048_576

        if not api_key:
            raise ValueError(
                "Inference.net API key is required, please set 'INFERENCE_API_KEY' "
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
            model = _INFERENCE_NET_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[InferenceNetDeployModelParameters]:
        return InferenceNetDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return inferencenet_generate_stream


register_proxy_model_adapter(
    InferenceNetLLMClient,
    supported_models=[
        ModelMetadata(
            model=[
                "kimi-k3.1-pro-cyber",
                "moonshotai/kimi-k3.1-pro",
            ],
            context_length=1_048_576,
            max_output_length=1_048_576,
            description="Kimi K3.1 Pro models via Inference.net",
            link="https://inference.net/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=[
                "deepseek-v4.1-flash-1017-cyber",
                "deepseek-v4.1-flash-1017",
                "deepseek-v4.1-flash",
            ],
            context_length=1_040_000,
            max_output_length=393_216,
            description="DeepSeek V4.1 Flash models via Inference.net",
            link="https://inference.net/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["glm-5.3"],
            context_length=1_048_576,
            max_output_length=943_718,
            description="GLM-5.3 model via Inference.net",
            link="https://inference.net/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["glm-5.3-flash"],
            context_length=1_048_576,
            max_output_length=262_144,
            description="GLM-5.3 Flash model via Inference.net",
            link="https://inference.net/models",
            function_calling=True,
        ),
        ModelMetadata(
            model=["inference-net/schematron-v2-turbo"],
            context_length=128_000,
            max_output_length=8_192,
            description=(
                "Schematron V2 Turbo structured extraction model via Inference.net"
            ),
            link="https://inference.net/models",
            function_calling=False,
        ),
    ],
)
