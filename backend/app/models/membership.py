
from datetime import datetime
from typing import Literal

from bson import ObjectId
from pydantic import BaseModel, Field, field_validator


MembershipRole = Literal[
    "owner",
    "admin",
    "member"
]

MembershipStatus = Literal[
    "active",
    "pending",
    "suspended"
]


class MembershipPublic(BaseModel):
    """Public information about a tenant membership."""

    id: str
    user_id: str
    tenant_id: str
    role: MembershipRole
    status: MembershipStatus
    joined_at: datetime | None = None
    created_at: datetime


class MembershipCreate(BaseModel):
    """Request model for adding a user to a workspace."""

    user_id: str = Field(
        min_length=24,
        max_length=24,
        description="MongoDB ID of the user to add."
    )

    role: Literal["admin", "member"] = "member"

    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, value: str) -> str:
        if not ObjectId.is_valid(value):
            raise ValueError("Invalid user ID.")
        return value



class MembershipStatusUpdate(BaseModel):
    """Request model for changing a membership status."""

    status: Literal["active", "suspended"]
