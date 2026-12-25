"""Proxy models."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dbgpt.model.proxy.llms.aimlapi import AimlapiLLMClient
    from dbgpt.model.proxy.llms.anubisrouter import AnubisRouterLLMClient
    from dbgpt.model.proxy.llms.burncloud import BurnCloudLLMClient
    from dbgpt.model.proxy.llms.chatgpt import OpenAILLMClient
    from dbgpt.model.proxy.llms.claude import ClaudeLLMClient
    from dbgpt.model.proxy.llms.deepseek import DeepseekLLMClient
    from dbgpt.model.proxy.llms.gemini import GeminiLLMClient
    from dbgpt.model.proxy.llms.gitee import GiteeLLMClient
    from dbgpt.model.proxy.llms.github_copilot import GithubCopilotLLMClient
    from dbgpt.model.proxy.llms.groq import GroqLLMClient
    from dbgpt.model.proxy.llms.inferencenet import InferenceNetLLMClient
    from dbgpt.model.proxy.llms.infiniai import InfiniAILLMClient
    from dbgpt.model.proxy.llms.litellm import LiteLLMClient
    from dbgpt.model.proxy.llms.minimax import MiniMaxLLMClient
    from dbgpt.model.proxy.llms.mistral import MistralLLMClient
    from dbgpt.model.proxy.llms.moonshot import MoonshotLLMClient
    from dbgpt.model.proxy.llms.nvidia import NvidiaLLMClient
    from dbgpt.model.proxy.llms.ollama import OllamaLLMClient
    from dbgpt.model.proxy.llms.orcarouter import OrcaRouterLLMClient
    from dbgpt.model.proxy.llms.siliconflow import SiliconFlowLLMClient
    from dbgpt.model.proxy.llms.spark import SparkLLMClient
    from dbgpt.model.proxy.llms.synthorai import SynthoraiLLMClient
    from dbgpt.model.proxy.llms.tongyi import TongyiLLMClient
    from dbgpt.model.proxy.llms.vercel import VercelAIGatewayLLMClient
    from dbgpt.model.proxy.llms.wenxin import WenxinLLMClient
    from dbgpt.model.proxy.llms.xai import XaiLLMClient
    from dbgpt.model.proxy.llms.yi import YiLLMClient
    from dbgpt.model.proxy.llms.zhipu import ZhipuLLMClient


def __lazy_import(name):
    module_path = {
        "OpenAILLMClient": "dbgpt.model.proxy.llms.chatgpt",
        "BurnCloudLLMClient": "dbgpt.model.proxy.llms.burncloud",
        "ClaudeLLMClient": "dbgpt.model.proxy.llms.claude",
        "GeminiLLMClient": "dbgpt.model.proxy.llms.gemini",
        "AimlapiLLMClient": "dbgpt.model.proxy.llms.aimlapi",
        "AnubisRouterLLMClient": "dbgpt.model.proxy.llms.anubisrouter",
        "SiliconFlowLLMClient": "dbgpt.model.proxy.llms.siliconflow",
        "SparkLLMClient": "dbgpt.model.proxy.llms.spark",
        "TongyiLLMClient": "dbgpt.model.proxy.llms.tongyi",
        "WenxinLLMClient": "dbgpt.model.proxy.llms.wenxin",
        "ZhipuLLMClient": "dbgpt.model.proxy.llms.zhipu",
        "YiLLMClient": "dbgpt.model.proxy.llms.yi",
        "MoonshotLLMClient": "dbgpt.model.proxy.llms.moonshot",
        "NvidiaLLMClient": "dbgpt.model.proxy.llms.nvidia",
        "OllamaLLMClient": "dbgpt.model.proxy.llms.ollama",
        "OrcaRouterLLMClient": "dbgpt.model.proxy.llms.orcarouter",
        "SynthoraiLLMClient": "dbgpt.model.proxy.llms.synthorai",
        "DeepseekLLMClient": "dbgpt.model.proxy.llms.deepseek",
        "GithubCopilotLLMClient": "dbgpt.model.proxy.llms.github_copilot",
        "GiteeLLMClient": "dbgpt.model.proxy.llms.gitee",
        "InferenceNetLLMClient": "dbgpt.model.proxy.llms.inferencenet",
        "InfiniAILLMClient": "dbgpt.model.proxy.llms.infiniai",
        "LiteLLMClient": "dbgpt.model.proxy.llms.litellm",
        "MiniMaxLLMClient": "dbgpt.model.proxy.llms.minimax",
        "GroqLLMClient": "dbgpt.model.proxy.llms.groq",
        "MistralLLMClient": "dbgpt.model.proxy.llms.mistral",
        "VercelAIGatewayLLMClient": "dbgpt.model.proxy.llms.vercel",
        "XaiLLMClient": "dbgpt.model.proxy.llms.xai",
    }

    if name in module_path:
        module = __import__(module_path[name], fromlist=[name])
        return getattr(module, name)
    else:
        raise AttributeError(f"module {__name__} has no attribute {name}")


def __getattr__(name):
    return __lazy_import(name)


__all__ = [
    "OpenAILLMClient",
    "BurnCloudLLMClient",
    "ClaudeLLMClient",
    "GeminiLLMClient",
    "TongyiLLMClient",
    "ZhipuLLMClient",
    "WenxinLLMClient",
    "AimlapiLLMClient",
    "AnubisRouterLLMClient",
    "SiliconFlowLLMClient",
    "SparkLLMClient",
    "YiLLMClient",
    "MoonshotLLMClient",
    "NvidiaLLMClient",
    "OllamaLLMClient",
    "OrcaRouterLLMClient",
    "SynthoraiLLMClient",
    "DeepseekLLMClient",
    "GithubCopilotLLMClient",
    "GiteeLLMClient",
    "InferenceNetLLMClient",
    "InfiniAILLMClient",
    "LiteLLMClient",
    "MiniMaxLLMClient",
    "GroqLLMClient",
    "MistralLLMClient",
    "VercelAIGatewayLLMClient",
    "XaiLLMClient",
]
