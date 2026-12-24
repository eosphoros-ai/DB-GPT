"""Tests for Morse proxy LLM client."""

import os
from unittest.mock import patch

import pytest

from dbgpt.model.proxy.llms.morse import (
    _MORSE_DEFAULT_MODEL,
    MorseDeployModelParameters,
    MorseLLMClient,
)


class TestMorseDefaults:
    """Test Morse default configuration."""

    def test_default_model(self):
        assert _MORSE_DEFAULT_MODEL == "deepseek/deepseek-v4.1-flash"

    @patch.dict(os.environ, {"MORSE_API_KEY": "test-key"})
    def test_client_default_model(self):
        client = MorseLLMClient()
        assert client.default_model == "deepseek/deepseek-v4.1-flash"

    @patch.dict(os.environ, {"MORSE_API_KEY": "test-key"})
    def test_client_custom_model(self):
        client = MorseLLMClient(model="z-ai/glm-5.3")
        assert client.default_model == "z-ai/glm-5.3"

    def test_deploy_params_provider(self):
        assert MorseDeployModelParameters.provider == "proxy/morse"

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_api_key_raises(self):
        with pytest.raises(ValueError, match="MORSE_API_KEY"):
            MorseLLMClient()


class TestMorseModelList:
    """Test Morse model registration."""

    def test_models_registered(self):
        from dbgpt.model.adapter.base import get_supported_models

        models = {
            m.model: m
            for m in get_supported_models("llm")
            if m.provider == "proxy/morse"
        }
        assert set(models) == {
            "deepseek/deepseek-v4.1-flash",
            "deepseek/deepseek-v4-pro",
            "z-ai/glm-5.3",
            "qwen/qwen3.6-35b-a3b",
            "qwen/qwen3-coder",
            "moonshotai/kimi-k3.1-pro",
        }
        assert models["deepseek/deepseek-v4.1-flash"].context_length == 1_048_576
