from typing import Any, Dict, List, Optional, Union

from dbgpt._private.pydantic import BaseModel, Field
from dbgpt.core.interface.message import ModelMessage
from dbgpt.model.base import WorkerApplyType
from dbgpt.model.parameter import WorkerType

WORKER_MANAGER_SERVICE_TYPE = "service"
WORKER_MANAGER_SERVICE_NAME = "WorkerManager"


class PromptRequest(BaseModel):
    model: str
    messages: List[ModelMessage] = Field(
        default_factory=list, description="List of ModelMessage objects"
    )
    prompt: str = None
    temperature: float = None
    top_p: Optional[float] = None
    top_k: Optional[int] = None
    max_new_tokens: int = None
    stop: Optional[Union[str, List[str]]] = None
    stop_token_ids: List[int] = []
    context_len: int = None
    echo: bool = True
    span_id: str = None
    metrics: bool = False
    """Whether to return metrics of inference"""
    version: str = "v2"
    """Message version, default to v2"""
    context: Dict[str, Any] = None
    """Context information for the model"""
    presence_penalty: Optional[float] = None
    frequency_penalty: Optional[float] = None
    chat_model: Optional[bool] = True
    """Whether to use chat model"""
    tools: Optional[List[Dict[str, Any]]] = None
    """Native function definitions, retained across remote worker requests."""
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None

    def to_worker_params(self) -> Dict[str, Any]:
        """Forward tool-call replay data without including it in regular dumps."""
        params = self.dict(exclude_none=True, exclude={"messages"})
        params["messages"] = [
            m.to_worker_dict(exclude_none=True) for m in self.messages
        ]
        return params


class EmbeddingsRequest(BaseModel):
    model: str
    input: List[str]
    worker_type: str = WorkerType.TEXT2VEC.value
    span_id: Optional[str] = None
    query: Optional[str] = None
    """For rerank model, query is required"""


class CountTokenRequest(BaseModel):
    model: str
    prompt: str


class ModelMetadataRequest(BaseModel):
    model: str


class WorkerApplyRequest(BaseModel):
    model: str
    apply_type: WorkerApplyType
    worker_type: WorkerType = WorkerType.LLM
    params: Dict = Field(
        default_factory=dict,
        description="Additional parameters for the apply operation",
    )
    apply_user: Optional[str] = Field(
        None, description="The user name for the apply operation"
    )


class WorkerParameterRequest(BaseModel):
    model: str
    worker_type: WorkerType = WorkerType.LLM


class WorkerStartupRequest(BaseModel):
    """Request to start a worker"""

    host: str
    port: int
    model: str
    worker_type: WorkerType
    params: Dict
    delete_after: Optional[bool] = Field(
        False,
        description="Whether to delete the worker after operation. For debugging and "
        "delete worker from model memory.",
    )
    worker_name: Optional[str] = Field(None, description="The name of the worker.")
    sys_code: Optional[str] = Field(
        None, description="The system code for the worker, used for authentication"
    )
    user_name: Optional[str] = Field(
        None, description="The user name for the worker, used for authentication"
    )

    @property
    def deploy_params(self) -> Dict:
        """Keep the custom provider ID for routing and use its OpenAI adapter."""
        provider = self.params.get("provider") or ""
        if self.worker_type == WorkerType.LLM and provider.startswith("custom/"):
            return {**self.params, "provider": "proxy/openai"}
        return self.params
