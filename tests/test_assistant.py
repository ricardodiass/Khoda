from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.modules.assistant.dependencies import get_assistant_provider
from app.modules.assistant.providers import AssistantHistoryMessage
from app.modules.assistant.services import create_conversation
from app.modules.authentication.models import User
from app.modules.authentication.security import hash_password

TEST_PASSWORD = "Test-password-2026!"


def authenticate_user(
    client: TestClient,
    db: Session,
    email: str,
) -> tuple[int, str]:
    user = User(
        name="Usuário de Teste",
        email=email,
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    response = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    return user.id, response.json()["csrf_token"]


def test_assistant_routes_require_authentication(
    client: TestClient,
) -> None:
    responses = [
        client.get("/assistant/conversations"),
        client.get("/assistant/conversations/1"),
        client.post(
            "/assistant/conversations",
            json={"title": "Teste"},
        ),
        client.post(
            "/assistant/conversations/1/messages",
            json={"content": "Olá"},
        ),
    ]

    assert all(response.status_code == 401 for response in responses)


def test_assistant_write_requires_csrf(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id, _ = authenticate_user(
        client,
        db_session,
        "assistant-csrf@example.com",
    )

    conversation = create_conversation(db_session, user_id)

    responses = [
        client.post(
            "/assistant/conversations",
            json={"title": "Teste"},
        ),
        client.post(
            f"/assistant/conversations/{conversation.id}/messages",
            json={"content": "Olá"},
        ),
    ]

    assert all(response.status_code == 403 for response in responses)


def test_create_assistant_conversation(
    client: TestClient,
    db_session: Session,
) -> None:
    _, csrf_token = authenticate_user(
        client,
        db_session,
        "assistant-create@example.com",
    )

    response = client.post(
        "/assistant/conversations",
        json={"title": "  Minha loja  "},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 201
    assert response.json()["title"] == "Minha loja"
    assert response.json()["id"] is not None


def test_list_assistant_conversations_only_returns_owner_data(
    client: TestClient,
    db_session: Session,
) -> None:
    user_a_id, _ = authenticate_user(
        client,
        db_session,
        "assistant-list-a@example.com",
    )

    user_b = User(
        name="Outro Usuário",
        email="assistant-list-b@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(user_b)
    db_session.commit()
    db_session.refresh(user_b)

    own_conversation = create_conversation(
        db_session,
        user_a_id,
        "Minha conversa",
    )

    create_conversation(
        db_session,
        user_b.id,
        "Conversa de outra pessoa",
    )

    response = client.get("/assistant/conversations")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == own_conversation.id


def test_get_assistant_conversation_with_messages(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id, csrf_token = authenticate_user(
        client,
        db_session,
        "assistant-detail@example.com",
    )

    created = client.post(
        "/assistant/conversations",
        json={"title": "Atendimento"},
        headers={"X-CSRF-Token": csrf_token},
    )

    conversation_id = created.json()["id"]

    sent = client.post(
        f"/assistant/conversations/{conversation_id}/messages",
        json={"content": "Olá, Khoda!"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert sent.status_code == 201

    response = client.get(f"/assistant/conversations/{conversation_id}")

    assert response.status_code == 200
    assert response.json()["id"] == conversation_id
    assert response.json()["messages"][0]["role"] == "user"
    assert response.json()["messages"][0]["content"] == "Olá, Khoda!"


def test_cannot_get_another_users_conversation(
    client: TestClient,
    db_session: Session,
) -> None:
    authenticate_user(
        client,
        db_session,
        "assistant-owner@example.com",
    )

    other_user = User(
        name="Dono da Conversa",
        email="assistant-other@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(other_user)
    db_session.commit()
    db_session.refresh(other_user)

    conversation = create_conversation(db_session, other_user.id)

    response = client.get(f"/assistant/conversations/{conversation.id}")

    assert response.status_code == 404


def test_cannot_send_message_to_another_users_conversation(
    client: TestClient,
    db_session: Session,
) -> None:
    _, csrf_token = authenticate_user(
        client,
        db_session,
        "assistant-sender@example.com",
    )

    other_user = User(
        name="Dono da Conversa",
        email="assistant-message-owner@example.com",
        password_hash=hash_password(TEST_PASSWORD),
        is_active=True,
        is_superuser=False,
    )

    db_session.add(other_user)
    db_session.commit()
    db_session.refresh(other_user)

    conversation = create_conversation(db_session, other_user.id)

    response = client.post(
        f"/assistant/conversations/{conversation.id}/messages",
        json={"content": "Tentativa de acesso"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"content": "   "},
        {"content": "Olá", "role": "assistant"},
    ],
)
def test_assistant_message_rejects_invalid_payload(
    client: TestClient,
    db_session: Session,
    payload: dict,
) -> None:
    _, csrf_token = authenticate_user(
        client,
        db_session,
        "assistant-validation@example.com",
    )

    conversation = client.post(
        "/assistant/conversations",
        json={},
        headers={"X-CSRF-Token": csrf_token},
    )

    response = client.post(
        f"/assistant/conversations/{conversation.json()['id']}/messages",
        json=payload,
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422


class FakeAssistantProvider:
    def __init__(self) -> None:
        self.received_messages: list[AssistantHistoryMessage] = []

    def generate_reply(
        self,
        messages: Sequence[AssistantHistoryMessage],
    ) -> str:
        self.received_messages = list(messages)
        return "Olá! Sou o assistente da Khoda."


def test_send_assistant_message_without_provider(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id, csrf_token = authenticate_user(
        client,
        db_session,
        "assistant-no-provider@example.com",
    )

    app.dependency_overrides[get_assistant_provider] = lambda: None

    conversation = create_conversation(db_session, user_id)

    response = client.post(
        f"/assistant/conversations/{conversation.id}/messages",
        json={"content": "Olá, Khoda!"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["user_message"]["role"] == "user"
    assert data["user_message"]["content"] == "Olá, Khoda!"
    assert data["assistant_message"] is None
    assert data["ai_enabled"] is False
    assert data["notice"] is not None


def test_send_assistant_message_with_provider(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id, csrf_token = authenticate_user(
        client,
        db_session,
        "assistant-with-provider@example.com",
    )

    provider = FakeAssistantProvider()
    app.dependency_overrides[get_assistant_provider] = lambda: provider

    conversation = create_conversation(db_session, user_id)

    response = client.post(
        f"/assistant/conversations/{conversation.id}/messages",
        json={"content": "Como posso organizar minha loja?"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["user_message"]["role"] == "user"
    assert data["user_message"]["content"] == ("Como posso organizar minha loja?")
    assert data["assistant_message"]["role"] == "assistant"
    assert data["assistant_message"]["content"] == ("Olá! Sou o assistente da Khoda.")
    assert data["ai_enabled"] is True
    assert data["notice"] is None

    assert provider.received_messages == [
        {
            "role": "user",
            "content": "Como posso organizar minha loja?",
        }
    ]

    history = client.get(f"/assistant/conversations/{conversation.id}")

    assert history.status_code == 200
    assert [message["role"] for message in history.json()["messages"]] == [
        "user",
        "assistant",
    ]
