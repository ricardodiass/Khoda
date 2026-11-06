import httpx
import pytest

from app.core.config import settings
from app.modules.assistant.dependencies import get_assistant_provider
from app.modules.assistant.providers import (
    AssistantProviderError,
    OllamaProvider,
)


def create_provider() -> OllamaProvider:
    return OllamaProvider(
        base_url="http://127.0.0.1:11434/",
        model="qwen3.5:4b",
        timeout=120,
    )


class FakeResponse:
    def __init__(self, data: dict) -> None:
        self.data = data

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self.data


def test_ollama_provider_sends_history_and_returns_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    def fake_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        captured["url"] = url
        captured["payload"] = json
        captured["timeout"] = timeout

        return FakeResponse(
            {
                "message": {
                    "role": "assistant",
                    "content": "Olá! Sou o Khoda.",
                }
            }
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    provider = create_provider()
    reply = provider.generate_reply(
        [
            {"role": "user", "content": "Olá!"},
            {"role": "assistant", "content": "Como posso ajudar?"},
            {"role": "user", "content": "Quero organizar minha loja."},
        ]
    )

    assert reply == "Olá! Sou o Khoda."
    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["timeout"] == 120
    assert captured["payload"]["model"] == "qwen3.5:4b"
    assert captured["payload"]["stream"] is False
    assert captured["payload"]["think"] is False
    assert captured["payload"]["keep_alive"] == "30m"
    assert captured["payload"]["options"] == {
        "num_ctx": 4096,
        "num_predict": 1024,
    }
    assert captured["payload"]["messages"][0]["role"] == "system"
    assert "Assistente Khoda" in captured["payload"]["messages"][0]["content"]
    assert captured["payload"]["messages"][1:] == [
        {"role": "user", "content": "Olá!"},
        {"role": "assistant", "content": "Como posso ajudar?"},
        {"role": "user", "content": "Quero organizar minha loja."},
    ]


def test_ollama_provider_supports_remote_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict = {}

    def fake_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        captured["url"] = url

        return FakeResponse(
            {"message": {"role": "assistant", "content": "Resposta remota."}}
        )

    monkeypatch.setattr(httpx, "post", fake_post)

    provider = OllamaProvider(
        base_url="https://ai.khoda.internal",
        model="qwen3.5:4b",
    )

    reply = provider.generate_reply([{"role": "user", "content": "Teste remoto."}])

    assert reply == "Resposta remota."
    assert captured["url"] == "https://ai.khoda.internal/api/chat"


@pytest.mark.parametrize(
    ("base_url", "model", "timeout"),
    [
        ("ftp://servidor:11434", "qwen3.5:4b", 120),
        ("http://127.0.0.1:11434", "  ", 120),
        ("http://127.0.0.1:11434", "qwen3.5:4b", 0),
    ],
)
def test_ollama_provider_rejects_invalid_configuration(
    base_url: str,
    model: str,
    timeout: float,
) -> None:
    with pytest.raises(ValueError):
        OllamaProvider(
            base_url=base_url,
            model=model,
            timeout=timeout,
        )


def test_ollama_provider_rejects_empty_history() -> None:
    provider = create_provider()

    with pytest.raises(ValueError, match="histórico"):
        provider.generate_reply([])


def test_ollama_provider_handles_connection_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_post(url: str, *, json: dict, timeout: float) -> None:
        request = httpx.Request("POST", url)
        raise httpx.ConnectError("Servidor indisponível", request=request)

    monkeypatch.setattr(httpx, "post", failing_post)

    provider = create_provider()

    with pytest.raises(AssistantProviderError, match="servidor Ollama"):
        provider.generate_reply([{"role": "user", "content": "Olá!"}])


def test_ollama_provider_rejects_empty_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def empty_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        return FakeResponse({"message": {"role": "assistant", "content": "   "}})

    monkeypatch.setattr(httpx, "post", empty_post)

    provider = create_provider()

    with pytest.raises(AssistantProviderError, match="resposta válida"):
        provider.generate_reply([{"role": "user", "content": "Olá!"}])


def test_provider_dependency_returns_none_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_assistant_provider.cache_clear()
    monkeypatch.setattr(settings, "ai_provider", "disabled")

    try:
        assert get_assistant_provider() is None
    finally:
        get_assistant_provider.cache_clear()


def test_provider_dependency_creates_ollama_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_assistant_provider.cache_clear()
    monkeypatch.setattr(settings, "ai_provider", "ollama")
    monkeypatch.setattr(
        settings,
        "ollama_base_url",
        "http://192.168.1.100:11434",
    )
    monkeypatch.setattr(settings, "ollama_model", "qwen3.5:4b")
    monkeypatch.setattr(settings, "ollama_timeout_seconds", 180.0)
    monkeypatch.setattr(settings, "ollama_num_ctx", 4096)
    monkeypatch.setattr(settings, "ollama_keep_alive", "30m")
    monkeypatch.setattr(settings, "ollama_num_predict", 1024)

    try:
        provider = get_assistant_provider()

        assert isinstance(provider, OllamaProvider)
        assert provider.base_url == "http://192.168.1.100:11434"
        assert provider.model == "qwen3.5:4b"
        assert provider.timeout == 180.0
        assert provider.keep_alive == "30m"
        assert provider.num_predict == 1024
    finally:
        get_assistant_provider.cache_clear()


def test_ollama_provider_warns_when_generation_reaches_token_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def limited_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        return FakeResponse(
            {
                "message": {
                    "role": "assistant",
                    "content": "Resposta parcialmente gerada.",
                },
                "done": True,
                "done_reason": "length",
            }
        )

    monkeypatch.setattr(httpx, "post", limited_post)

    provider = create_provider()
    reply = provider.generate_reply(
        [{"role": "user", "content": "Explique o planejamento da loja."}]
    )

    assert reply.startswith("Resposta parcialmente gerada.")
    assert "atingiu o limite de geração" in reply
    assert "mesmo após as tentativas de continuação" in reply
    assert reply.count("Resposta parcialmente gerada.") == 1


def test_ollama_provider_continues_when_generation_reaches_token_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = iter(
        [
            {
                "message": {"role": "assistant", "content": "Primeira parte."},
                "done_reason": "length",
            },
            {
                "message": {"role": "assistant", "content": "Segunda parte."},
                "done_reason": "stop",
            },
        ]
    )
    captured_messages = []

    def fake_post(url: str, *, json: dict, timeout: float) -> FakeResponse:
        captured_messages.append(list(json["messages"]))
        return FakeResponse(next(responses))

    monkeypatch.setattr(httpx, "post", fake_post)

    provider = create_provider()
    reply = provider.generate_reply(
        [{"role": "user", "content": "Explique o planejamento da loja."}]
    )

    assert reply == "Primeira parte.\nSegunda parte."
    assert len(captured_messages) == 2
    assert captured_messages[1][-2:] == [
        {"role": "assistant", "content": "Primeira parte."},
        {
            "role": "user",
            "content": (
                "Continue exatamente do ponto em que parou. "
                "Não repita o conteúdo anterior. "
                "Conclua a resposta mantendo sua formatação."
            ),
        },
    ]
