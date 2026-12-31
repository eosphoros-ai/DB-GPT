from typing import Any, Dict, List, Optional, Union

from dbgpt.component import SystemApp
from dbgpt.core import (
    MessageStorageItem,
    StorageConversation,
    StorageInterface,
)
from dbgpt.core.interface.message import ConversationIdentifier, _append_view_messages
from dbgpt.storage.metadata._base_dao import REQ, RES
from dbgpt.util.pagination_utils import PaginationResult
from dbgpt.vis.client import vis_name_change
from dbgpt_serve.core import BaseService

from ...feedback.api.endpoints import get_service
from ..api.schemas import MessageVo, ServeRequest, ServerResponse
from ..config import SERVE_SERVICE_COMPONENT_NAME, ServeConfig
from ..models.models import ServeDao, ServeEntity


class Service(BaseService[ServeEntity, ServeRequest, ServerResponse]):
    """The service class for Conversation"""

    name = SERVE_SERVICE_COMPONENT_NAME

    def __init__(
        self,
        system_app: SystemApp,
        config: ServeConfig,
        dao: Optional[ServeDao] = None,
        storage: Optional[StorageInterface[StorageConversation, Any]] = None,
        message_storage: Optional[StorageInterface[MessageStorageItem, Any]] = None,
    ):
        self._system_app = None
        self._serve_config: ServeConfig = config
        self._dao: ServeDao = dao
        self._storage = storage
        self._message_storage = message_storage
        super().__init__(system_app)

    def init_app(self, system_app: SystemApp) -> None:
        """Initialize the service

        Args:
            system_app (SystemApp): The system app
        """
        super().init_app(system_app)
        self._dao = self._dao or ServeDao(self._serve_config)
        self._system_app = system_app

    @property
    def dao(self) -> ServeDao:
        """Returns the internal DAO."""
        return self._dao

    @property
    def config(self) -> ServeConfig:
        """Returns the internal ServeConfig."""
        return self._serve_config

    def create(self, request: REQ) -> RES:
        raise NotImplementedError()

    @property
    def conv_storage(self) -> StorageInterface:
        """The conversation storage, store the conversation items."""
        if self._storage:
            return self._storage
        from ..serve import Serve

        return Serve.call_on_current_serve(
            self._system_app, lambda serve: serve.conv_storage
        )

    @property
    def message_storage(self) -> StorageInterface:
        """The message storage, store the messages of one conversation."""
        if self._message_storage:
            return self._message_storage
        from ..serve import Serve

        return Serve.call_on_current_serve(
            self._system_app,
            lambda serve: serve.message_storage,
        )

    def create_storage_conv(
        self, request: Union[ServeRequest, Dict[str, Any]], load_message: bool = True
    ) -> StorageConversation:
        conv_storage = self.conv_storage
        message_storage = self.message_storage
        if not conv_storage or not message_storage:
            raise RuntimeError(
                "Can't get the conversation storage or message storage from current "
                "serve component."
            )
        if isinstance(request, dict):
            request = ServeRequest(**request)
        storage_conv: StorageConversation = StorageConversation(
            conv_uid=request.conv_uid,
            chat_mode=request.chat_mode,
            user_name=request.user_name,
            sys_code=request.sys_code,
            conv_storage=conv_storage,
            message_storage=message_storage,
            load_message=load_message,
        )
        return storage_conv

    def update(self, request: ServeRequest) -> ServerResponse:
        """Update a Conversation entity

        Args:
            request (ServeRequest): The request

        Returns:
            ServerResponse: The response
        """
        # TODO: implement your own logic here
        # Build the query request from the request
        query_request = {
            # "id": request.id
        }
        return self.dao.update(query_request, update_request=request)

    def get(self, request: ServeRequest) -> Optional[ServerResponse]:
        """Get a Conversation entity

        Args:
            request (ServeRequest): The request

        Returns:
            ServerResponse: The response
        """
        # TODO: implement your own logic here
        # Build the query request from the request
        query_request = request
        return self.dao.get_one(query_request)

    def is_conversation_owner(
        self, conv_uid: str, user_name: str, sys_code: Optional[str] = None
    ) -> bool:
        """Return whether the user owns the conversation in the active storage."""
        if not user_name:
            return False
        conversation = self.conv_storage.load(
            ConversationIdentifier(conv_uid), StorageConversation
        )
        if conversation is None or conversation.user_name != user_name:
            return False
        if sys_code is not None and conversation.sys_code != sys_code:
            return False
        return True

    def delete(self, request: ServeRequest) -> bool:
        """Delete a conversation and its messages when the user owns it.

        Args:
            request (ServeRequest): The request

        Returns:
            bool: Whether the conversation was deleted
        """
        if not self.is_conversation_owner(
            request.conv_uid, request.user_name, request.sys_code
        ):
            return False
        conv: StorageConversation = self.create_storage_conv(request)
        conv.delete()
        return True

    def clear(self, request: ServeRequest) -> bool:
        """Clear a conversation and its messages when the user owns it.

        Args:
            request (ServeRequest): The request

        Returns:
            bool: Whether the conversation was cleared
        """
        if not self.is_conversation_owner(
            request.conv_uid, request.user_name, request.sys_code
        ):
            return False
        conv: StorageConversation = self.create_storage_conv(request)
        conv.clear()
        return True

    def get_list(self, request: ServeRequest) -> List[ServerResponse]:
        """Get a list of Conversation entities

        Args:
            request (ServeRequest): The request

        Returns:
            List[ServerResponse]: The response
        """
        # TODO: implement your own logic here
        # Build the query request from the request
        query_request = request
        return self.dao.get_list(query_request)

    def get_list_by_page(
        self, request: ServeRequest, page: int, page_size: int
    ) -> PaginationResult[ServerResponse]:
        """Get a list of Conversation entities by page

        Args:
            request (ServeRequest): The request
            page (int): The page number
            page_size (int): The page size

        Returns:
            List[ServerResponse]: The response
        """
        return self.dao.get_conv_by_page(request, page, page_size)

    def get_history_messages(
        self, request: Union[ServeRequest, Dict[str, Any]]
    ) -> List[MessageVo]:
        """Get a list of Conversation entities

        Args:
            request (ServeRequest): The request

        Returns:
            List[ServerResponse]: The response
        """
        from ...file.serve import Serve as FileServe

        file_serve = FileServe.get_instance(self.system_app)

        conv: StorageConversation = self.create_storage_conv(request)
        result = []
        messages = _append_view_messages(conv.messages)

        feedback_service = get_service()

        feedbacks = feedback_service.list_conv_feedbacks(conv_uid=request.conv_uid)
        fb_map = {fb.message_id: fb.to_dict() for fb in feedbacks}

        for msg in messages:
            feedback = {}
            if (
                msg.round_index is not None
                and fb_map.get(str(msg.round_index)) is not None
            ):
                feedback = fb_map.get(str(msg.round_index))

            result.append(
                MessageVo(
                    role=msg.type,
                    context=vis_name_change(
                        msg.get_view_markdown_text(file_serve.replace_uri)
                    ),
                    order=msg.round_index,
                    model_name=msg.additional_kwargs.get("model_name")
                    or self.config.default_model,
                    feedback=feedback,
                )
            )
        return result
