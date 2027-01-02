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
from dbgpt.model.utils.models_dev import get_models_dev_models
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


HIPS_API_BASE = "https://ai.hips.com/v1"
_HIPS_DEFAULT_MODEL = "deepseek-v4.1-flash"
_HIPS_DEFAULT_CONTEXT_LENGTH = 131_072


def _hips_models() -> List[ModelMetadata]:
    """HIPS chat models, read from the bundled model catalog."""
    return [
        ModelMetadata(
            model=entry["model"],
            context_length=entry["context_length"],
            max_output_length=entry["max_output_length"],
            description=entry["description"],
            label=entry["name"],
            link="https://hips.com/inference/models",
            function_calling=entry["function_calling"],
        )
        for entry in get_models_dev_models("proxy/hips") or []
    ]


@auto_register_resource(
    label=_("HIPS Proxy LLM"),
    category=ResourceCategory.LLM_CLIENT,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("HIPS proxy LLM configuration."),
    documentation_url="https://hips.com/docs",
    show_in_ui=False,
)
@dataclass
class HipsDeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy model parameters for HIPS."""

    provider: str = "proxy/hips"

    api_base: Optional[str] = field(
        default="${env:HIPS_API_BASE:-https://ai.hips.com/v1}",
        metadata={"help": _("The base url of the HIPS API.")},
    )

    api_key: Optional[str] = field(
        default="${env:HIPS_API_KEY}",
        metadata={
            "help": _("The API key of the HIPS API."),
            "tags": "privacy",
        },
    )


async def hips_generate_stream(
    model: ProxyModel, tokenizer, params, device, context_len=2048
):
    client: HipsLLMClient = model.proxy_llm_client
    request = parse_model_request(params, client.default_model, stream=True)
    async for r in client.generate_stream(request):
        yield r


class HipsLLMClient(OpenAILLMClient):
    """HIPS LLM client using OpenAI-compatible endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        api_version: Optional[str] = None,
        model: Optional[str] = _HIPS_DEFAULT_MODEL,
        proxies: Optional["ProxiesTypes"] = None,
        timeout: Optional[int] = 240,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        openai_client: Optional["ClientType"] = None,
        openai_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        api_base = api_base or os.getenv("HIPS_API_BASE") or HIPS_API_BASE
        api_key = api_key or os.getenv("HIPS_API_KEY")
        model = model or _HIPS_DEFAULT_MODEL
        model_alias = model_alias or model
        if not context_length:
            context_length = next(
                (m.context_length for m in _hips_models() if m.model == model),
                _HIPS_DEFAULT_CONTEXT_LENGTH,
            )

        if not api_key:
            raise ValueError(
                "HIPS API key is required, please set 'HIPS_API_KEY' "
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
            model = _HIPS_DEFAULT_MODEL
        return model

    @classmethod
    def param_class(cls) -> Type[HipsDeployModelParameters]:
        return HipsDeployModelParameters

    @classmethod
    def generate_stream_function(
        cls,
    ) -> Optional[Union[GenerateStreamFunction, AsyncGenerateStreamFunction]]:
        return hips_generate_stream


register_proxy_model_adapter(HipsLLMClient, supported_models=_hips_models())
