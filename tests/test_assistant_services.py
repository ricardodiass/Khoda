from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.assistant.models import (
    AssistantConversation,
    AssistantMessage,
)
from app.modules.assistant.providers import (
    AssistantHistoryMessage,
    AssistantProviderError,
)
from app.modules.assistant.services import (
    create_conversation,
    create_user_message,
    get_conversation,
    list_conversations,
    submit_user_message,
)
from app.modules.authentication.models import User


def create_test_user(db: Session, email: str) -> User:
    user = User(
        name="Usuário de Teste",
        email=email,
        password_hash="test-password-hash",
        is_active=True,
        is_superuser=False,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def test_create_conversation(db_session: Session) -> None:
    user = create_test_user(db_session, "assistant1@example.com")

    conversation = create_conversation(
        db_session,
        user.id,
        "Minha primeira conversa",
    )

    assert conversation.id is not None
    assert conversation.user_id == user.id
    assert conversation.title == "Minha primeira conversa"
    assert conversation.created_at is not None
    assert conversation.updated_at is not None


def test_list_conversations_only_returns_owner_conversations(
    db_session: Session,
) -> None:
    user_a = create_test_user(db_session, "assistant2@example.com")
    user_b = create_test_user(db_session, "assistant3@example.com")

    conversation_a = create_conversation(db_session, user_a.id, "Conversa A1")
    create_conversation(db_session, user_a.id, "Conversa A2")
    create_conversation(db_session, user_b.id, "Conversa B1")

    conversations = list_conversations(db_session, user_a.id)

    assert len(conversations) == 2
    assert all(item.user_id == user_a.id for item in conversations)
    assert conversation_a.id in [item.id for item in conversations]


def test_list_conversations_supports_pagination(
    db_session: Session,
) -> None:
    user = create_test_user(db_session, "assistant4@example.com")

    for index in range(3):
        create_conversation(db_session, user.id, f"Conversa {index}")

    conversations = list_conversations(
        db_session,
        user.id,
        offset=1,
        limit=1,
    )

    assert len(conversations) == 1


def test_get_conversation_returns_messages(
    db_session: Session,
) -> None:
    user = create_test_user(db_session, "assistant5@example.com")

    conversation = create_conversation(db_session, user.id)

    create_user_message(
        db_session,
        user.id,
        conversation.id,
        "Olá, Khoda!",
    )

    result = get_conversation(
        db_session,
        user.id,
        conversation.id,
    )

    assert result is not None
    assert result.id == conversation.id
    assert len(result.messages) == 1
    assert result.messages[0].role == "user"
    assert result.messages[0].content == "Olá, Khoda!"


def test_get_conversation_does_not_expose_another_users_conversation(
    db_session: Session,
) -> None:
    user_a = create_test_user(db_session, "assistant6@example.com")
    user_b = create_test_user(db_session, "assistant7@example.com")

    conversation = create_conversation(db_session, user_a.id)

    result = get_conversation(
        db_session,
        user_b.id,
        conversation.id,
    )

    assert result is None


def test_create_user_message(db_session: Session) -> None:
    user = create_test_user(db_session, "assistant8@example.com")
    conversation = create_conversation(db_session, user.id)

    message = create_user_message(
        db_session,
        user.id,
        conversation.id,
        "Quais produtos tenho em estoque?",
    )

    assert message is not None
    assert message.id is not None
    assert message.conversation_id == conversation.id
    assert message.role == "user"
    assert message.content == "Quais produtos tenho em estoque?"


def test_create_user_message_rejects_another_users_conversation(
    db_session: Session,
) -> None:
    user_a = create_test_user(db_session, "assistant9@example.com")
    user_b = create_test_user(db_session, "assistant10@example.com")

    conversation = create_conversation(db_session, user_a.id)

    message = create_user_message(
        db_session,
        user_b.id,
        conversation.id,
        "Tentativa de acesso indevido",
    )

    assert message is None

    messages = db_session.scalars(
        select(AssistantMessage).where(
            AssistantMessage.conversation_id == conversation.id
        )
    ).all()

    assert messages == []


def test_create_user_message_updates_conversation_timestamp(
    db_session: Session,
) -> None:
    user = create_test_user(db_session, "assistant11@example.com")
    conversation = create_conversation(db_session, user.id)

    previous_updated_at = conversation.updated_at

    create_user_message(
        db_session,
        user.id,
        conversation.id,
        "Atualizar atividade da conversa",
    )

    db_session.refresh(conversation)

    updated_at = conversation.updated_at

    if previous_updated_at.tzinfo is None:
        previous_updated_at = previous_updated_at.replace(tzinfo=UTC)

    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)

    assert updated_at >= previous_updated_at
    assert updated_at <= datetime.now(UTC) + timedelta(seconds=1)


def test_assistant_models_are_registered() -> None:
    assert AssistantConversation.__tablename__ == "assistant_conversations"
    assert AssistantMessage.__tablename__ == "assistant_messages"


class FakeAssistantProvider:
    def __init__(
        self,
        reply: str = "Resposta de teste do Khoda.",
        fail: bool = False,
    ) -> None:
        self.reply = reply
        self.fail = fail
        self.received_messages: list[AssistantHistoryMessage] | None = None

    def generate_reply(
        self,
        messages: Sequence[AssistantHistoryMessage],
    ) -> str:
        self.received_messages = list(messages)

        if self.fail:
            raise AssistantProviderError("Falha simulada.")

        return self.reply


def test_submit_user_message_without_provider(
    db_session: Session,
) -> None:
    user = create_test_user(db_session, "assistant12@example.com")
    conversation = create_conversation(db_session, user.id)

    result = submit_user_message(
        db_session,
        user.id,
        conversation.id,
        "Olá, Khoda!",
        None,
    )

    assert result is not None
    assert result.user_message.role == "user"
    assert result.user_message.content == "Olá, Khoda!"
    assert result.assistant_message is None
    assert result.ai_enabled is False
    assert result.notice is not None

    messages = db_session.scalars(
        select(AssistantMessage).where(
            AssistantMessage.conversation_id == conversation.id
        )
    ).all()

    assert len(messages) == 1
    assert messages[0].role == "user"


def test_submit_user_message_with_provider(
    db_session: Session,
) -> None:
    user = create_test_user(db_session, "assistant13@example.com")
    conversation = create_conversation(db_session, user.id)
    other_conversation = create_conversation(db_session, user.id)

    create_user_message(
        db_session,
        user.id,
        conversation.id,
        "Mensagem anterior",
    )

    db_session.add(
        AssistantMessage(
            conversation_id=conversation.id,
            role="assistant",
            content="Resposta anterior",
        )
    )
    db_session.commit()

    create_user_message(
        db_session,
        user.id,
        other_conversation.id,
        "Mensagem de outra conversa",
    )

    provider = FakeAssistantProvider("Olá! Sou o Khoda.")

    result = submit_user_message(
        db_session,
        user.id,
        conversation.id,
        "Como posso organizar minha loja?",
        provider,
    )

    assert result is not None
    assert result.ai_enabled is True
    assert result.notice is None
    assert result.user_message.content == "Como posso organizar minha loja?"
    assert result.assistant_message is not None
    assert result.assistant_message.role == "assistant"
    assert result.assistant_message.content == "Olá! Sou o Khoda."

    assert provider.received_messages == [
        {"role": "user", "content": "Mensagem anterior"},
        {"role": "assistant", "content": "Resposta anterior"},
        {"role": "user", "content": "Como posso organizar minha loja?"},
    ]


def test_submit_user_message_when_provider_fails(
    db_session: Session,
) -> None:
    user = create_test_user(db_session, "assistant14@example.com")
    conversation = create_conversation(db_session, user.id)
    provider = FakeAssistantProvider(fail=True)

    result = submit_user_message(
        db_session,
        user.id,
        conversation.id,
        "Preciso de uma recomendação.",
        provider,
    )

    assert result is not None
    assert result.user_message.content == "Preciso de uma recomendação."
    assert result.assistant_message is None
    assert result.ai_enabled is True
    assert result.notice is not None
    assert "não foi possível" in result.notice

    messages = db_session.scalars(
        select(AssistantMessage).where(
            AssistantMessage.conversation_id == conversation.id
        )
    ).all()

    assert len(messages) == 1
    assert messages[0].role == "user"
