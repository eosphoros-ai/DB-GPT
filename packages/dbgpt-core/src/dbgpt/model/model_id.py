"""LLM deployment IDs are distinct from the model names sent to providers."""

import hashlib
import re
from typing import Dict, Iterable, Optional, Tuple
from urllib.parse import urlsplit

from dbgpt.core.interface.parameter import LLMDeployModelParameters
from dbgpt.model.base import ModelType
from dbgpt.util.configure.manager import _resolve_env_vars


def gateway_endpoint(params: LLMDeployModelParameters) -> Tuple[str, str]:
    """Return the canonical endpoint and a hostname safe for display."""
    base = getattr(params, "api_base", None)
    if not base or not (params.provider or "").startswith("proxy/"):
        return "", ""
    url = urlsplit(_resolve_env_vars(base).strip())
    host = url.hostname
    if not host:
        return "", ""
    if ":" in host:
        host = f"[{host}]"
    if url.port and url.port != {"http": 80, "https": 443}.get(url.scheme):
        host = f"{host}:{url.port}"
    return f"{url.scheme}://{host}{url.path.rstrip('/')}", host


def configured_provider_key(params: LLMDeployModelParameters) -> Optional[str]:
    """Identify a configured gateway independently of labels and credentials."""
    provider = params.provider
    identifier = params.provider_id
    if identifier is not None:
        if not (provider or "").startswith("proxy/"):
            raise ValueError("provider_id applies only to proxy providers")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", identifier):
            raise ValueError(
                "Invalid provider_id, expected a short URL-safe identifier"
            )
    else:
        endpoint, _ = gateway_endpoint(params)
        if not endpoint:
            return provider
        identifier = hashlib.sha256(f"{provider}\0{endpoint}".encode()).hexdigest()[:16]
    return f"{provider}~{identifier}"


def provider_display_info(params: LLMDeployModelParameters) -> Dict[str, str]:
    """Only send the configured label and host to the model registry."""
    _, host = gateway_endpoint(params)
    return {"name": (params.provider_name or "").strip(), "host": host}


def qualify_model_id(provider: Optional[str], model: str) -> str:
    """Build a routing ID from a provider ID and an unmodified deployment name."""
    return f"{provider}/{model}" if provider else model


def split_model_id(model_id: str) -> Tuple[Optional[str], str]:
    """Only split known provider prefixes. Model names may contain slashes."""
    prefix, _, rest = model_id.partition("/")
    if prefix in ("proxy", "custom"):
        provider, _, name = rest.partition("/")
        if provider and name:
            return f"{prefix}/{provider}", name
    elif rest and prefix in (
        ModelType.HF,
        ModelType.VLLM,
        ModelType.MLX,
        ModelType.LLAMA_CPP,
        ModelType.LLAMA_CPP_SERVER,
    ):
        return prefix, rest
    return None, model_id


def resolve_model_id(requested: str, available: Iterable[str]) -> Optional[str]:
    """Accept a legacy name only if it identifies one deployment across replicas."""
    provider, name = split_model_id(requested)
    matches = set()
    for model_id in available:
        if requested == model_id:
            return model_id
        key, model = split_model_id(model_id)
        if model == name and (
            not provider or (key or "").partition("~")[0] == provider
        ):
            matches.add(model_id)
    if len(matches) > 1:
        raise ValueError(
            f"Ambiguous model '{requested}'. Choose a provider: "
            + ", ".join(sorted(matches))
        )
    return next(iter(matches), None)


def resolve_llm_worker_key(requested: str, keys: Iterable[str]) -> Optional[str]:
    """Resolve an LLM name against registry keys without matching other workers."""
    model_id = resolve_model_id(
        requested, (key.removesuffix("@llm") for key in keys if key.endswith("@llm"))
    )
    return f"{model_id}@llm" if model_id else None
