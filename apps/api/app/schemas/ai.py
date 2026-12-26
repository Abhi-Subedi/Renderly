"""AI assistant + background schemas (Stage 6)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.scene import SceneConfig


class ConversationMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=1000)


class SceneAssistantRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=500)
    current_config: SceneConfig
    messages: list[ConversationMessage] = Field(default_factory=list, max_length=20)
    model_id: UUID | None = None  # persisted to proposal history when given


class SceneChange(BaseModel):
    path: str
    from_value: object = Field(default=None, alias="from")
    to: object = None


class SceneProposalResponse(BaseModel):
    summary: str
    config: SceneConfig
    changes: list[SceneChange]
    warnings: list[str]


class BackgroundCreate(BaseModel):
    model_id: UUID | None = None
    prompt: str = Field(min_length=1, max_length=500)


class BackgroundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    model_id: UUID | None = None
    prompt: str
    provider: str
    kind: str = "backdrop"
    status: str
    width: int | None = None
    height: int | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
