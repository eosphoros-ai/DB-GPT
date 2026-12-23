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
    from httpx._types import ProxiesTypes  # type: ignore[attr-defined]
    from openai import AsyncAzureOpenAI, AsyncOpenAI

    ClientType = Union[AsyncAzureOpenAI, AsyncOpenAI]


_RAPIDMLX_DEFAULT_MODEL = "mlx-community/Qwen3.5-4B-MLX-4bit"
_RAPIDMLX_DEFAULT_API_BASE = "http://localhost:8000/v1"
_RAPIDMLX_DEFAULT_CONTEXT_LENGTH = 32 * 1024


@auto_register_resource(
    label=_("Rapid-MLX Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Rapid-MLX proxy LLM configuration."),
    documentation_url="https://rapidmlx.com/docs/",
    show_in_ui=False,
)
@dataclass
class RapidMLXDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Rapid-MLX."""

    provider: str = "proxy/rapidmlx"

    api_base: Optional[str] = field(
        default=f"${{env:RAPIDMLX_API_BASE:-{_RAPIDMLX_DEFAULT_API_BASE}}}",
        metadata={"help": _("The base URL of the Rapid-MLX API.")},
    )

    api_key: Optional[str] = field(
        default="${env:RAPIDMLX_API_KEY:-}",
        metadata={"help": _("The optional Rapid-MLX API key."), "tags": "privacy"},
    )


async def rapidmlx_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: RapidMLXLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for output in client.generate_stream(request):
        yield output


class RapidMLXLLMClient(OpenAILLMClient):
    """LLM client for a local Rapid-MLX OpenAI-compatible server."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _RAPIDMLX_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = (
            self._resolve_env_vars(api_base)
            or os.getenv("RAPIDMLX_API_BASE")
            or _RAPIDMLX_DEFAULT_API_BASE
        )
        # The OpenAI SDK requires a key even for an unauthenticated local server.
        api_key = self._resolve_env_vars(api_key) or os.getenv("RAPIDMLX_API_KEY")
        model = model or _RAPIDMLX_DEFAULT_MODEL

        super().__init__(
            api_key=api_key or "EMPTY",
            api_base=api_base,
            api_type=api_type or "open_ai",
            api_version=api_version,
            model=model,
            proxies=proxies,
            timeout=timeout,
            model_alias=model_alias or model,
            context_length=context_length or _RAPIDMLX_DEFAULT_CONTEXT_LENGTH,
            openai_client=openai_client,
            openai_kwargs=openai_kwargs,
            **kwargs,
        )

    @property
    def default_model(self) -> str:
        return self._model or _RAPIDMLX_DEFAULT_MODEL

    @classmethod
    def param_class(cls) -> Type[RapidMLXDeployModelParameters]:
        return RapidMLXDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return rapidmlx_generate_stream


register_proxy_model_adapter(
    RapidMLXLLMClient,
    supported_models=[
        ModelMetadata(
            model=[_RAPIDMLX_DEFAULT_MODEL, "qwen3.5-4b-4bit"],
            context_length=_RAPIDMLX_DEFAULT_CONTEXT_LENGTH,
            function_calling=True,
        ),
    ],
)
