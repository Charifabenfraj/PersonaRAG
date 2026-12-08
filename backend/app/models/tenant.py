
from datetime import datetime
from pydantic import BaseModel, Field


class TenantCreate(BaseModel):
    """Data required to create a workspace."""

    name: str = Field(
        min_length=3,
        max_length=80
    )

    description: str | None = Field(
        default=None,
        max_length=500
    )


class TenantPublic(BaseModel):
    """Public information about a workspace."""

    id: str
    name: str
    slug: str
    description: str | None = None
    created_by: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
