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


ANUBIS_ROUTER_API_BASE = "https://api.anubisrouter.com/v1"
_ANUBIS_ROUTER_DEFAULT_MODEL = "anthropic/claude-sonnet-5.5"


@auto_register_resource(
    label=_("Anubis Router Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Anubis Router proxy LLM configuration."),
    documentation_url="https://anubisrouter.com",
    show_in_ui=False,
)
@dataclass
class AnubisRouterDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Anubis Router."""

    provider: str = "proxy/anubisrouter"

    api_base: Optional[str] = field(
        default="${env:ANUBIS_ROUTER_API_BASE:-https://api.anubisrouter.com/v1}",
        metadata={"help": _("The base url of the Anubis Router API.")},
    )

    api_key: Optional[str] = field(
        default="${env:ANUBIS_ROUTER_API_KEY}",
        metadata={
            "help": _("The API key of the Anubis Router API."),
            "tags": "privacy",
        },
    )


async def anubisrouter_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: AnubisRouterLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class AnubisRouterLLMClient(OpenAILLMClient):
    """Anubis Router LLM client using OpenAI-compatible endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _ANUBIS_ROUTER_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = (
            api_base or os.getenv("ANUBIS_ROUTER_API_BASE") or ANUBIS_ROUTER_API_BASE
        )
        api_key = api_key or os.getenv("ANUBIS_ROUTER_API_KEY")
        model = model or _ANUBIS_ROUTER_DEFAULT_MODEL
        model_alias = model_alias or model

        if not api_key:
            raise ValueError(
                "Anubis Router API key is required, please set "
                "'ANUBIS_ROUTER_API_KEY' in environment or pass it as an argument."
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
            model = _ANUBIS_ROUTER_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[AnubisRouterDeployModelParameters]:
        return AnubisRouterDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return anubisrouter_generate_stream


register_proxy_model_adapter(
    AnubisRouterLLMClient,
    supported_models=[
        ModelMetadata(
            model=["anthropic/claude-sonnet-5.5"],
            description="Anthropic Claude Sonnet 5.5 via Anubis Router",
            link="https://api.anubisrouter.com/v1/models",
        ),
        ModelMetadata(
            model=["anthropic/claude-haiku-5.5"],
            description="Anthropic Claude Haiku 5.5 via Anubis Router",
            link="https://api.anubisrouter.com/v1/models",
        ),
        ModelMetadata(
            model=["openai/gpt-6.2-sol"],
            description="OpenAI GPT-6.2 Sol via Anubis Router",
            link="https://api.anubisrouter.com/v1/models",
        ),
        ModelMetadata(
            model=["google/gemini-4-argon"],
            description="Google Gemini 4 Argon via Anubis Router",
            link="https://api.anubisrouter.com/v1/models",
        ),
        ModelMetadata(
            model=["deepseek/deepseek-v4.1-flash"],
            description="DeepSeek V4.1 Flash via Anubis Router",
            link="https://api.anubisrouter.com/v1/models",
        ),
    ],
)
