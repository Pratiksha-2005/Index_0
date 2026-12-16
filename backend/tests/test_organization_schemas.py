"""Unit tests for organization and membership Pydantic v2 schemas."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.db.base import Organization, OrganizationMembership
from app.modules.organizations.models import OrganizationRole
from app.modules.organizations.schemas import (
    MembershipCreate,
    MembershipResponse,
    MembershipRoleUpdate,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
)


def test_organization_create_normalizes_name_and_slug() -> None:
    """OrganizationCreate trims name and normalizes slug to lowercase."""
    payload = OrganizationCreate(name="  Acme Security  ", slug="  Acme-Sec-01  ")

    assert payload.name == "Acme Security"
    assert payload.slug == "acme-sec-01"


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("   ", "valid-slug"),
        ("x" * 256, "valid-slug"),
        ("Valid Org", "ab"),
        ("Valid Org", "a" * 101),
        ("Valid Org", "-leading-hyphen"),
        ("Valid Org", "trailing-hyphen-"),
        ("Valid Org", "double--hyphen"),
        ("Valid Org", "under_score"),
        ("Valid Org", "has space"),
        ("Valid Org", "bad!slug"),
    ],
)
def test_organization_create_rejects_invalid_name_or_slug(name: str, slug: str) -> None:
    """OrganizationCreate rejects blank/oversized names and invalid slugs."""
    with pytest.raises(ValidationError):
        OrganizationCreate(name=name, slug=slug)


def test_organization_create_rejects_unknown_fields() -> None:
    """OrganizationCreate rejects unexpected fields via extra='forbid'."""
    with pytest.raises(ValidationError):
        OrganizationCreate.model_validate(
            {
                "name": "Acme",
                "slug": "acme-org",
                "created_by": str(uuid.uuid4()),
            }
        )


def test_organization_update_preserves_omitted_fields_and_rejects_empty() -> None:
    """OrganizationUpdate allows partial updates and rejects empty/null/unknown inputs."""
    only_name = OrganizationUpdate(name="  New Name  ")
    assert only_name.name == "New Name"
    assert only_name.slug is None
    assert only_name.model_fields_set == {"name"}

    only_slug = OrganizationUpdate(slug="New-Slug-2")
    assert only_slug.name is None
    assert only_slug.slug == "new-slug-2"
    assert only_slug.model_fields_set == {"slug"}

    with pytest.raises(ValidationError):
        OrganizationUpdate()

    with pytest.raises(ValidationError):
        OrganizationUpdate.model_validate({"name": None})

    with pytest.raises(ValidationError):
        OrganizationUpdate.model_validate({"name": "Valid", "unknown": "x"})


def test_organization_response_from_orm_attributes() -> None:
    """OrganizationResponse serializes from an Organization ORM object."""
    now = datetime.now(UTC)
    org = Organization(
        id=uuid.uuid4(),
        name="INDEX_0 Labs",
        slug="index0-labs",
        created_by=uuid.uuid4(),
        created_at=now,
        updated_at=now,
    )

    resp = OrganizationResponse.model_validate(org)
    assert resp.id == org.id
    assert resp.name == "INDEX_0 Labs"
    assert resp.slug == "index0-labs"
    assert resp.created_by == org.created_by
    assert resp.created_at == now
    assert resp.updated_at == now


def test_membership_create_allows_member_admin_and_blocks_owner() -> None:
    """MembershipCreate accepts MEMBER/ADMIN, defaults to MEMBER, and rejects OWNER."""
    user_id = uuid.uuid4()

    default_member = MembershipCreate(user_id=user_id)
    assert default_member.role == OrganizationRole.MEMBER

    admin_member = MembershipCreate(user_id=user_id, role=OrganizationRole.ADMIN)
    assert admin_member.role == OrganizationRole.ADMIN

    with pytest.raises(ValidationError):
        MembershipCreate(user_id=user_id, role=OrganizationRole.OWNER)

    with pytest.raises(ValidationError):
        MembershipCreate.model_validate({"user_id": str(user_id), "extra_field": True})


def test_membership_role_update_accepts_all_roles_and_forbids_extras() -> None:
    """MembershipRoleUpdate accepts OWNER/ADMIN/MEMBER and rejects unknown fields."""
    for role in (OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.MEMBER):
        payload = MembershipRoleUpdate(role=role)
        assert payload.role == role

    with pytest.raises(ValidationError):
        MembershipRoleUpdate.model_validate({"role": "SUPERADMIN"})

    with pytest.raises(ValidationError):
        MembershipRoleUpdate.model_validate({"role": "ADMIN", "organization_id": str(uuid.uuid4())})


def test_membership_response_from_orm_attributes() -> None:
    """MembershipResponse serializes from an OrganizationMembership ORM object."""
    now = datetime.now(UTC)
    membership = OrganizationMembership(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        role=OrganizationRole.ADMIN,
        joined_at=now,
    )

    resp = MembershipResponse.model_validate(membership)
    assert resp.id == membership.id
    assert resp.organization_id == membership.organization_id
    assert resp.user_id == membership.user_id
    assert resp.role == OrganizationRole.ADMIN
    assert resp.joined_at == now
