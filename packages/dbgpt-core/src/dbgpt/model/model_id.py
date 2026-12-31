"""LLM deployment IDs are distinct from the model names sent to providers."""

from typing import Iterable, Optional, Tuple

from dbgpt.model.base import ModelType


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
    if split_model_id(requested)[0]:
        return requested if requested in available else None
    matches = set()
    for model_id in available:
        if requested == model_id:
            return model_id
        if split_model_id(model_id)[1] == requested:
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
