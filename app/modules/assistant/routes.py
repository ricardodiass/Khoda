from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.assistant.dependencies import get_assistant_provider
from app.modules.assistant.providers import AssistantProvider
from app.modules.assistant.schemas import (
    AssistantConversationCreate,
    AssistantConversationDetailResponse,
    AssistantConversationResponse,
    AssistantMessageCreate,
    AssistantMessageSubmissionResponse,
)
from app.modules.assistant.services import (
    create_conversation as create_conversation_service,
)
from app.modules.assistant.services import (
    get_conversation,
    list_conversations,
    submit_user_message,
)
from app.modules.authentication.dependencies import (
    get_current_user,
    require_csrf,
)
from app.modules.authentication.models import User

router = APIRouter(
    prefix="/assistant/conversations",
    tags=["Assistant"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
CsrfValidated = Annotated[None, Depends(require_csrf)]
AssistantProviderDependency = Annotated[
    AssistantProvider | None,
    Depends(get_assistant_provider),
]


@router.post(
    "",
    response_model=AssistantConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user_conversation(
    payload: AssistantConversationCreate,
    db: DatabaseSession,
    user: CurrentUser,
    csrf: CsrfValidated,
):
    return create_conversation_service(
        db,
        user.id,
        payload.title,
    )


@router.get("", response_model=list[AssistantConversationResponse])
def list_user_conversations(
    db: DatabaseSession,
    user: CurrentUser,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
):
    return list_conversations(
        db,
        user.id,
        offset,
        limit,
    )


@router.get(
    "/{conversation_id}",
    response_model=AssistantConversationDetailResponse,
)
def get_user_conversation(
    conversation_id: int,
    db: DatabaseSession,
    user: CurrentUser,
):
    conversation = get_conversation(
        db,
        user.id,
        conversation_id,
    )

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversa não encontrada.",
        )

    return conversation


@router.post(
    "/{conversation_id}/messages",
    response_model=AssistantMessageSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_user_message(
    conversation_id: int,
    payload: AssistantMessageCreate,
    db: DatabaseSession,
    user: CurrentUser,
    csrf: CsrfValidated,
    provider: AssistantProviderDependency,
):
    submission = submit_user_message(
        db,
        user.id,
        conversation_id,
        payload.content,
        provider,
    )

    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversa não encontrada.",
        )

    return submission
