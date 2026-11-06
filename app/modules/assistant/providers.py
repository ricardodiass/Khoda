from collections.abc import Sequence
from typing import Literal, Protocol, TypedDict

import httpx


class AssistantHistoryMessage(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class AssistantProvider(Protocol):
    def generate_reply(
        self,
        messages: Sequence[AssistantHistoryMessage],
    ) -> str: ...


class AssistantProviderError(Exception):
    pass


class OllamaProvider:
    INSTRUCTIONS = (
        "Você é o Assistente Khoda, especializado na gestão de uma loja "
        "virtual brasileira de roupas, tênis e acessórios. "
        "Responda em português do Brasil, com linguagem natural, clara e "
        "profissional. Prefira respostas objetivas e organizadas. "
        "Em perguntas simples, responda em poucas frases. "
        "Evite introduções longas e repetições. "
        "Você não possui acesso direto ao banco de dados, produtos, "
        "estoque, pedidos, clientes, vendas, arquivos ou WhatsApp da loja. "
        "Você só conhece as informações explicitamente incluídas nas "
        "mensagens recebidas nesta requisição. Não suponha acesso a "
        "outras conversas, arquivos ou dados externos. "
        "Nunca afirme ter consultado, analisado ou recebido dados que "
        "não estejam efetivamente presentes no contexto enviado. "
        "Não invente produtos, quantidades, preços, pedidos, resultados, "
        "históricos, integrações ou capacidades. "
        "Quando perguntarem sobre informações indisponíveis, explique "
        "claramente que não consegue consultá-las no momento. "
        "Você pode ajudar com planejamento, organização, ideias e "
        "recomendações gerais, mas não pode executar ações ou alterar "
        "dados da loja. Não prometa monitoramento, alertas ou automações "
        "que ainda não estejam implementados. "
        "Apresente somente a resposta final, sem pensamentos, rascunhos "
        "ou raciocínio interno. Diferencie fatos de estimativas e sugestões."
    )

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 120.0,
        num_ctx: int = 4096,
        keep_alive: str = "30m",
        num_predict: int = 1024,
    ) -> None:
        parsed_url = httpx.URL(base_url.strip())

        if parsed_url.scheme not in {"http", "https"} or not parsed_url.host:
            raise ValueError("O endereço do servidor Ollama é inválido.")

        if not model.strip():
            raise ValueError("O modelo Ollama não foi configurado.")

        if timeout <= 0:
            raise ValueError("O tempo limite deve ser maior que zero.")

        if not 1024 <= num_ctx <= 32768:
            raise ValueError("O contexto deve estar entre 1024 e 32768 tokens.")

        if not keep_alive.strip():
            raise ValueError("O tempo de permanência não pode ficar vazio.")

        if not 64 <= num_predict <= 2048:
            raise ValueError("O limite de geração deve estar entre 64 e 2048.")

        self.num_ctx = num_ctx
        self.keep_alive = keep_alive.strip()
        self.num_predict = num_predict

        self.base_url = str(parsed_url).rstrip("/")
        self.model = model.strip()
        self.timeout = timeout

    def generate_reply(
        self,
        messages: Sequence[AssistantHistoryMessage],
    ) -> str:
        if not messages:
            raise ValueError("O histórico da conversa está vazio.")

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": self.INSTRUCTIONS,
                },
                *[
                    {
                        "role": message["role"],
                        "content": message["content"],
                    }
                    for message in messages
                ],
            ],
            "stream": False,
            "think": False,
            "keep_alive": self.keep_alive,
            "options": {
                "num_ctx": self.num_ctx,
                "num_predict": self.num_predict,
            },
        }

        reply_parts: list[str] = []
        done_reason = None

        try:
            for attempt in range(3):
                response = httpx.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                    timeout=self.timeout,
                )
                response.raise_for_status()
                data = response.json()

                response_message = (
                    data.get("message") if isinstance(data, dict) else None
                )
                reply = (
                    response_message.get("content")
                    if isinstance(response_message, dict)
                    else None
                )

                if not isinstance(reply, str) or not reply.strip():
                    raise AssistantProviderError(
                        "O servidor Ollama não retornou uma resposta válida."
                    )

                reply = reply.strip()

                if reply not in reply_parts:
                    reply_parts.append(reply)

                done_reason = (
                    data.get("done_reason") if isinstance(data, dict) else None
                )

                if done_reason != "length" or attempt == 2:
                    break

                payload["messages"].extend(
                    [
                        {"role": "assistant", "content": reply},
                        {
                            "role": "user",
                            "content": (
                                "Continue exatamente do ponto em que parou. "
                                "Não repita o conteúdo anterior. "
                                "Conclua a resposta mantendo sua formatação."
                            ),
                        },
                    ]
                )

        except (httpx.HTTPError, ValueError) as exc:
            raise AssistantProviderError(
                "Não foi possível obter uma resposta do servidor Ollama."
            ) from exc

        reply = "\n".join(reply_parts).strip()

        if done_reason == "length":
            if reply.count("```") % 2:
                reply += "\n```"

            reply += (
                "\n\n> **Aviso:** esta resposta atingiu o limite de geração "
                "mesmo após as tentativas de continuação e pode estar incompleta."
            )

        return reply
