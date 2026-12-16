"""Pydantic v2 schemas for INDEX_0 projects."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, model_validator

MIN_PROJECT_NAME_LENGTH = 1
MAX_PROJECT_NAME_LENGTH = 255


def _validate_and_normalize_name(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < MIN_PROJECT_NAME_LENGTH:
        raise ValueError("Project name must not be blank.")
    if len(cleaned) > MAX_PROJECT_NAME_LENGTH:
        raise ValueError(
            f"Project name must not exceed {MAX_PROJECT_NAME_LENGTH} characters."
        )
    return cleaned


def _normalize_description(value: str) -> str | None:
    cleaned = value.strip()
    return cleaned or None


ProjectName = Annotated[str, AfterValidator(_validate_and_normalize_name)]
ProjectDescription = Annotated[str, AfterValidator(_normalize_description)]


class ProjectCreate(BaseModel):
    """Payload for creating a new project."""

    model_config = ConfigDict(extra="forbid")

    name: ProjectName
    description: ProjectDescription | None = None


class ProjectUpdate(BaseModel):
    """Partial update payload for an existing project."""

    model_config = ConfigDict(extra="forbid")

    name: ProjectName | None = None
    description: ProjectDescription | None = None

    @model_validator(mode="after")
    def validate_non_empty_update(self) -> "ProjectUpdate":
        """Reject empty updates and explicit null values for required name."""
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for a project update.")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Project name cannot be null.")
        return self


class ProjectResponse(BaseModel):
    """Public project representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
