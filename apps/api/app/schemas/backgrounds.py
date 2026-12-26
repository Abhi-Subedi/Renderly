"""Background library schemas (v0)."""

from uuid import UUID

from pydantic import BaseModel


class LibraryEntryResponse(BaseModel):
    id: str
    name: str
    category: str
    kind: str
    description: str
    width: int
    height: int


class MaterializeRequest(BaseModel):
    model_id: UUID | None = None
