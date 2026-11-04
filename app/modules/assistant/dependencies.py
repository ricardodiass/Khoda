from functools import lru_cache

from app.core.config import settings
from app.modules.assistant.providers import AssistantProvider, OllamaProvider


@lru_cache(maxsize=1)
def get_assistant_provider() -> AssistantProvider | None:
    if settings.ai_provider == "disabled":
        return None

    return OllamaProvider(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout=settings.ollama_timeout_seconds,
        num_ctx=settings.ollama_num_ctx,
        keep_alive=settings.ollama_keep_alive,
        num_predict=settings.ollama_num_predict,
    )
