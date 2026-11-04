from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AssistantConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=180)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None

        return value.strip() or None


class AssistantMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=10000)

    @field_validator("content")
    @classmethod
    def normalize_content(cls, value: str) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("A mensagem não pode estar vazia.")

        return normalized


class AssistantMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime


class AssistantConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    created_at: datetime
    updated_at: datetime


class AssistantConversationDetailResponse(AssistantConversationResponse):
    messages: list[AssistantMessageResponse]


class AssistantMessageSubmissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_message: AssistantMessageResponse
    assistant_message: AssistantMessageResponse | None
    ai_enabled: bool
    notice: str | None = None
