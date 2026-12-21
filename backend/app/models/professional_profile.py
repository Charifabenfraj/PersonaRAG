from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator


def normalize_items(values: list[str], max_items: int, max_length: int) -> list[str]:
    """Clean, validate and deduplicate a list of strings."""
    if len(values) > max_items:
        raise ValueError(f"Maximum {max_items} items allowed.")

    cleaned = []
    seen = set()

    for value in values:
        item = value.strip()

        if not item:
            continue

        if len(item) > max_length:
            raise ValueError(
                f"Each item must contain at most {max_length} characters."
            )

        normalized = item.casefold()

        if normalized not in seen:
            cleaned.append(item)
            seen.add(normalized)

    return cleaned


class ProfessionalProfileCreate(BaseModel):
    """Professional information provided when creating a profile."""

    job_title: str | None = Field(default=None, min_length=2, max_length=100)
    domain: str | None = Field(default=None, min_length=2, max_length=100)
    experience_years: int | None = Field(default=None, ge=0, le=60)
    skills: list[str] = Field(default_factory=list, max_length=30)
    bio: str | None = Field(default=None, max_length=2000)
    goals: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("job_title", "domain", "bio", mode="before")
    @classmethod
    def normalize_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, values: list[str]) -> list[str]:
        return normalize_items(values, max_items=30, max_length=80)

    @field_validator("goals")
    @classmethod
    def normalize_goals(cls, values: list[str]) -> list[str]:
        return normalize_items(values, max_items=20, max_length=300)


class ProfessionalProfileUpdate(BaseModel):
    """Fields that can be updated on a professional profile."""

    job_title: str | None = Field(default=None, min_length=2, max_length=100)
    domain: str | None = Field(default=None, min_length=2, max_length=100)
    experience_years: int | None = Field(default=None, ge=0, le=60)
    skills: list[str] | None = Field(default=None, max_length=30)
    bio: str | None = Field(default=None, max_length=2000)
    goals: list[str] | None = Field(default=None, max_length=20)

    @field_validator("job_title", "domain", "bio", mode="before")
    @classmethod
    def normalize_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("skills")
    @classmethod
    def normalize_skills(cls, values):
        if values is None:
            return values
        return normalize_items(values, max_items=30, max_length=80)

    @field_validator("goals")
    @classmethod
    def normalize_goals(cls, values):
        if values is None:
            return values
        return normalize_items(values, max_items=20, max_length=300)


class ProfessionalProfilePublic(BaseModel):
    """Public representation of a professional profile."""

    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(alias="_id")
    user_id: str
    tenant_id: str

    job_title: str | None = None
    domain: str | None = None
    experience_years: int | None = None
    skills: list[str] = Field(default_factory=list)
    bio: str | None = None
    goals: list[str] = Field(default_factory=list)

    created_at: datetime
    updated_at: datetime
