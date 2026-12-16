"""FastAPI dependencies for organization membership and role-based authorization."""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.organizations.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
)
from app.modules.users.models import User


def get_current_organization_membership(
    organization_id: Annotated[uuid.UUID, Path()],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> OrganizationMembership:
    """Authenticate caller first, then verify membership in the path organization."""
    row = db.execute(
        select(Organization.id, OrganizationMembership)
        .outerjoin(
            OrganizationMembership,
            (OrganizationMembership.organization_id == Organization.id)
            & (OrganizationMembership.user_id == current_user.id),
        )
        .where(Organization.id == organization_id)
    ).one_or_none()

    if row is None:
        raise NotFoundError("Organization not found.")

    _, membership = row
    if membership is None:
        raise ForbiddenError("You are not a member of this organization.")

    return membership


def require_organization_roles(
    *allowed_roles: OrganizationRole,
) -> Callable[..., OrganizationMembership]:
    """Build a FastAPI dependency requiring the caller to hold one of allowed_roles.

    Standard role policies:
    - View organization: OWNER, ADMIN, MEMBER
    - Manage organization settings: OWNER, ADMIN
    - Add/remove members: OWNER, ADMIN
    - Change member roles: OWNER, ADMIN
    - Owner-only operations: OWNER
    """
    if not allowed_roles:
        raise ValueError("At least one OrganizationRole must be provided.")

    invalid_roles = [role for role in allowed_roles if not isinstance(role, OrganizationRole)]
    if invalid_roles:
        raise ValueError(
            "All allowed roles must be OrganizationRole enum members."
        )

    allowed = frozenset(allowed_roles)

    def _require_organization_roles(
        membership: Annotated[
            OrganizationMembership,
            Depends(get_current_organization_membership),
        ],
    ) -> OrganizationMembership:
        if membership.role not in allowed:
            raise ForbiddenError("Insufficient organization permissions.")
        return membership

    return _require_organization_roles
