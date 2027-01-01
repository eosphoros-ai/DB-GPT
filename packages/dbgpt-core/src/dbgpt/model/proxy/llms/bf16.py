"""BF16.ai chat models using the OpenAI-compatible proxy."""

from dataclasses import dataclass, field
from typing import Optional, Type

from dbgpt.core import ModelMetadata
from dbgpt.model.proxy.base import register_proxy_model_adapter
from dbgpt.util.i18n_utils import _

from .chatgpt import OpenAICompatibleDeployModelParameters, OpenAILLMClient

BF16_API_BASE = "https://api.bf16.ai/v1"
_DEFAULT_MODEL = "qwen/qwen4-35b-a3b-uncensored"

# Model IDs and limits from https://api.bf16.ai/v1/models.
_MODELS = [
    ModelMetadata(
        model=_DEFAULT_MODEL,
        label="Qwen4 35B-A3B (Uncensored)",
        context_length=1_048_576,
        max_output_length=131_072,
        function_calling=True,
    ),
    ModelMetadata(
        model="deepseek/deepseek-v4.1-flash-uncensored",
        label="DeepSeek V4.1 Flash (Uncensored)",
        context_length=1_048_576,
        max_output_length=130_000,
        function_calling=True,
    ),
]


@dataclass
class BF16DeployModelParameters(OpenAICompatibleDeployModelParameters):
    """Deploy parameters for BF16.ai."""

    provider: str = "proxy/bf16"
    api_base: Optional[str] = field(
        default=f"${{env:BF16_API_BASE:-{BF16_API_BASE}}}",
        metadata={"help": _("The base URL of the BF16.ai API.")},
    )
    api_key: Optional[str] = field(
        default="${env:BF16_API_KEY}",
        metadata={"help": _("The BF16.ai API key."), "tags": "privacy"},
    )


class BF16LLMClient(OpenAILLMClient):
    """Use BF16.ai credentials and keep the full catalog ID on requests."""

    @classmethod
    def param_class(cls) -> Type[BF16DeployModelParameters]:
        return BF16DeployModelParameters

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        api_type: Optional[str] = None,
        model: Optional[str] = None,
        model_alias: Optional[str] = None,
        context_length: Optional[int] = None,
        **kwargs,
    ):
        # Resolve and validate before the shared client can fall back to OpenAI.
        key = self._resolve_env_vars(
            api_key if api_key is not None else BF16DeployModelParameters.api_key
        )
        if not key or not key.strip():
            raise ValueError("Set BF16_API_KEY or pass a BF16.ai API key.")
        base = self._resolve_env_vars(api_base or BF16DeployModelParameters.api_base)
        model = model or _DEFAULT_MODEL
        if context_length is None:
            context_length = next(
                (m.context_length for m in _MODELS if m.model == model), None
            )
        super().__init__(
            api_key=key,
            api_base=base or BF16_API_BASE,
            api_type=api_type or "open_ai",
            model=model,
            model_alias=model_alias or model,
            context_length=context_length,
            **kwargs,
        )


register_proxy_model_adapter(BF16LLMClient, supported_models=_MODELS)
