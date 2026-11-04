from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.assistant.models import (
    AssistantConversation,
    AssistantMessage,
)
from app.modules.assistant.providers import (
    AssistantHistoryMessage,
    AssistantProvider,
    AssistantProviderError,
)


def create_conversation(
    db: Session,
    user_id: int,
    title: str | None = None,
) -> AssistantConversation:
    conversation = AssistantConversation(
        user_id=user_id,
        title=title,
    )

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return conversation


def list_conversations(
    db: Session,
    user_id: int,
    offset: int = 0,
    limit: int = 50,
) -> list[AssistantConversation]:
    statement = (
        select(AssistantConversation)
        .where(AssistantConversation.user_id == user_id)
        .order_by(
            AssistantConversation.updated_at.desc(),
            AssistantConversation.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    )

    return list(db.scalars(statement).all())


def get_conversation(
    db: Session,
    user_id: int,
    conversation_id: int,
) -> AssistantConversation | None:
    statement = (
        select(AssistantConversation)
        .options(selectinload(AssistantConversation.messages))
        .where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.user_id == user_id,
        )
    )

    return db.scalar(statement)


def create_user_message(
    db: Session,
    user_id: int,
    conversation_id: int,
    content: str,
) -> AssistantMessage | None:
    conversation = db.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.user_id == user_id,
        )
    )

    if conversation is None:
        return None

    message = AssistantMessage(
        conversation_id=conversation.id,
        role="user",
        content=content,
    )

    conversation.updated_at = datetime.now(UTC)

    db.add(message)
    db.commit()
    db.refresh(message)

    return message


@dataclass(frozen=True)
class AssistantMessageSubmission:
    user_message: AssistantMessage
    assistant_message: AssistantMessage | None
    ai_enabled: bool
    notice: str | None = None


def submit_user_message(
    db: Session,
    user_id: int,
    conversation_id: int,
    content: str,
    provider: AssistantProvider | None,
) -> AssistantMessageSubmission | None:
    user_message = create_user_message(
        db,
        user_id,
        conversation_id,
        content,
    )

    if user_message is None:
        return None

    if provider is None:
        return AssistantMessageSubmission(
            user_message=user_message,
            assistant_message=None,
            ai_enabled=False,
            notice=(
                "Mensagem registrada. A inteligência artificial "
                "ainda não está configurada."
            ),
        )

    statement = (
        select(AssistantMessage)
        .where(
            AssistantMessage.conversation_id == conversation_id,
            AssistantMessage.role.in_(["user", "assistant"]),
        )
        .order_by(
            AssistantMessage.created_at.desc(),
            AssistantMessage.id.desc(),
        )
        .limit(20)
    )

    history_records = list(db.scalars(statement).all())
    history_records.reverse()

    history: list[AssistantHistoryMessage] = [
        {
            "role": message.role,
            "content": message.content,
        }
        for message in history_records
    ]

    try:
        reply = provider.generate_reply(history)
    except AssistantProviderError:
        return AssistantMessageSubmission(
            user_message=user_message,
            assistant_message=None,
            ai_enabled=True,
            notice=(
                "Sua mensagem foi registrada, mas não foi possível "
                "obter uma resposta da inteligência artificial. "
                "Tente novamente."
            ),
        )

    assistant_message = AssistantMessage(
        conversation_id=conversation_id,
        role="assistant",
        content=reply,
    )

    conversation = db.scalar(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.user_id == user_id,
        )
    )

    if conversation is None:
        return None

    conversation.updated_at = datetime.now(UTC)

    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)

    return AssistantMessageSubmission(
        user_message=user_message,
        assistant_message=assistant_message,
        ai_enabled=True,
    )
