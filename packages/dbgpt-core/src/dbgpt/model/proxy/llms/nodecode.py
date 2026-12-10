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

NODECODE_HEADERS = {
    "HTTP-Referer": "https://github.com/eosphoros-ai/DB-GPT",
    "X-Title": "DB GPT",
}

if TYPE_CHECKING:
    from httpx._types import ProxiesTypes, ProxyTypes
    from openai import AsyncAzureOpenAI, AsyncOpenAI

    ClientType = Union[AsyncAzureOpenAI, AsyncOpenAI]


_NODECODE_DEFAULT_MODEL = "nodecode-cyber-v1"
_NODECODE_DEFAULT_API_BASE = "https://api.nodecode.ai/v1"
_NODECODE_DEFAULT_CONTEXT_LENGTH = 1_048_576
_NODECODE_MODEL_CONTEXT_LENGTHS: Dict[str, int] = {
    "nodecode-cyber-v1": 1_048_576,
    "nodecode-decide-v1": 32_768,
}


@auto_register_resource(
    label=_("Nodecode Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("Nodecode proxy LLM configuration."),
    documentation_url="https://nodecode.ai/docs/cyber",
    show_in_ui=False,
)
@dataclass
class NodecodeDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for Nodecode."""

    provider: str = "proxy/nodecode"

    api_base: Optional[str] = field(
        default="${env:NODECODE_API_BASE:-https://api.nodecode.ai/v1}",
        metadata={"help": _("The base url of the Nodecode API.")},
    )

    api_key: Optional[str] = field(
        default="${env:NODECODE_API_KEY}",
        metadata={"help": _("The API key of the Nodecode API."), "tags": "privacy"},
    )


async def nodecode_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: NodecodeLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class NodecodeLLMClient(OpenAILLMClient):
    """Nodecode LLM Client using OpenAI-compatible endpoints.

    Nodecode serves the Cyber v1 security-focused coding and reasoning model
    (``nodecode-cyber-v1``, 1M context window, 128K max output, tool calling,
    and zero data retention) behind an OpenAI-compatible REST API.
    See https://nodecode.ai/docs/cyber for endpoint and model details.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _NODECODE_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        proxy: Optional["ProxyTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        resolved_api_base = self._resolve_env_vars(api_base)
        resolved_api_key = self._resolve_env_vars(api_key)
        resolved_api_type = self._resolve_env_vars(api_type)

        api_base = (
            resolved_api_base
            or os.getenv("NODECODE_API_BASE")
            or _NODECODE_DEFAULT_API_BASE
        )
        api_key = resolved_api_key or os.getenv("NODECODE_API_KEY")
        api_type = resolved_api_type or "open_ai"
        model = model or _NODECODE_DEFAULT_MODEL
        model_alias = model_alias or model

        if not context_length:
            context_length = _NODECODE_MODEL_CONTEXT_LENGTHS.get(
                model, _NODECODE_DEFAULT_CONTEXT_LENGTH
            )

        if not api_key:
            raise ValueError(
                "Nodecode API key is required, please set 'NODECODE_API_KEY' "
                "in environment or pass it as an argument."
            )

        super().__init__(
            api_key=api_key,
            api_base=api_base,
            api_type=api_type,
            api_version=api_version,
            model=model,
            proxies=proxies,
            proxy=proxy,
            timeout=timeout,
            model_alias=model_alias,
            context_length=context_length,
            openai_client=openai_client,
            openai_kwargs=openai_kwargs,
            **kwargs,
        )
        if hasattr(self.client, "with_options"):
            existing_headers = dict(getattr(self.client, "_custom_headers", {}) or {})
            merged_headers = {**NODECODE_HEADERS, **existing_headers}
            self._client = self.client.with_options(default_headers=merged_headers)

    @property
    def default_model(self) -> str:
        model = self._model
        if not model:
            model = _NODECODE_DEFAULT_MODEL
        return model

    @classmethod
    def new_client(
        cls,
        model_params: NodecodeDeployModelParameters,
        default_executor=None,
    ) -> "NodecodeLLMClient":
        """Create a new client with the model parameters."""
        return cls(
            api_key=model_params.api_key,
            api_base=model_params.api_base,
            api_type=model_params.api_type,
            api_version=model_params.api_version,
            model=model_params.real_provider_model_name,
            proxy=model_params.http_proxy,
            model_alias=model_params.real_provider_model_name,
            context_length=model_params.context_length,
        )

    @classmethod
    def param_class(cls) -> Type[NodecodeDeployModelParameters]:
        return NodecodeDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return nodecode_generate_stream


register_proxy_model_adapter(
    NodecodeLLMClient,
    supported_models=[
        ModelMetadata(
            model=["nodecode-cyber-v1"],
            context_length=1_048_576,
            max_output_length=131_072,
            description=(
                "Nodecode Cyber v1 model with 1M context, tool calling, "
                "and zero data retention"
            ),
            link="https://nodecode.ai/docs/cyber",
            function_calling=True,
        ),
    ],
)
