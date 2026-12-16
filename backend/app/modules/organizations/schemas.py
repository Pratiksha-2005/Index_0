"""Pydantic v2 schemas for INDEX_0 organizations and memberships."""

import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.modules.organizations.models import OrganizationRole

MIN_ORGANIZATION_NAME_LENGTH = 1
MAX_ORGANIZATION_NAME_LENGTH = 255
MIN_ORGANIZATION_SLUG_LENGTH = 3
MAX_ORGANIZATION_SLUG_LENGTH = 100

_SLUG_CHARS_REGEX = re.compile(r"^[a-z0-9-]+$")
_SLUG_VALID_REGEX = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _validate_and_normalize_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Organization name must not be blank.")
    if len(cleaned) > MAX_ORGANIZATION_NAME_LENGTH:
        raise ValueError(
            f"Organization name must not exceed {MAX_ORGANIZATION_NAME_LENGTH} characters."
        )
    return cleaned


def _validate_and_normalize_slug(value: str) -> str:
    normalized = value.strip().lower()
    if (
        len(normalized) < MIN_ORGANIZATION_SLUG_LENGTH
        or len(normalized) > MAX_ORGANIZATION_SLUG_LENGTH
    ):
        raise ValueError(
            f"Organization slug must be between {MIN_ORGANIZATION_SLUG_LENGTH} "
            f"and {MAX_ORGANIZATION_SLUG_LENGTH} characters."
        )
    if not _SLUG_CHARS_REGEX.fullmatch(normalized):
        raise ValueError(
            "Organization slug may contain only lowercase letters, numbers, and hyphens."
        )
    if normalized.startswith("-") or normalized.endswith("-"):
        raise ValueError("Organization slug must not start or end with a hyphen.")
    if "--" in normalized or not _SLUG_VALID_REGEX.fullmatch(normalized):
        raise ValueError("Organization slug must not contain consecutive hyphens.")
    return normalized


OrganizationName = Annotated[str, AfterValidator(_validate_and_normalize_name)]
OrganizationSlug = Annotated[str, AfterValidator(_validate_and_normalize_slug)]


class OrganizationCreate(BaseModel):
    """Payload for creating a new organization."""

    model_config = ConfigDict(extra="forbid")

    name: OrganizationName
    slug: OrganizationSlug


class OrganizationUpdate(BaseModel):
    """Partial update payload for an existing organization."""

    model_config = ConfigDict(extra="forbid")

    name: OrganizationName | None = None
    slug: OrganizationSlug | None = None

    @model_validator(mode="after")
    def validate_non_empty_update(self) -> "OrganizationUpdate":
        """Reject empty updates and explicit null values for required fields."""
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided for an organization update.")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Organization name cannot be null.")
        if "slug" in self.model_fields_set and self.slug is None:
            raise ValueError("Organization slug cannot be null.")
        return self


class OrganizationResponse(BaseModel):
    """Public organization representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class MembershipCreate(BaseModel):
    """Payload for inviting or adding a user to an organization."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    role: OrganizationRole = Field(default=OrganizationRole.MEMBER)

    @field_validator("role")
    @classmethod
    def disallow_owner_assignment(cls, value: OrganizationRole) -> OrganizationRole:
        """Prevent clients from assigning OWNER through member invitation."""
        if value == OrganizationRole.OWNER:
            raise ValueError("Cannot assign OWNER role through member invitation.")
        return value


class MembershipRoleUpdate(BaseModel):
    """Payload for updating a member's organization role."""

    model_config = ConfigDict(extra="forbid")

    role: OrganizationRole


class MembershipResponse(BaseModel):
    """Public organization membership representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    user_id: uuid.UUID
    role: OrganizationRole
    joined_at: datetime
