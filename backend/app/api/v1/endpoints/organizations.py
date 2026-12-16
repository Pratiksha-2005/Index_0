"""Organization CRUD API v1 endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.organizations.dependencies import require_organization_roles
from app.modules.organizations.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
)
from app.modules.organizations.schemas import (
    MembershipCreate,
    MembershipResponse,
    MembershipRoleUpdate,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
)
from app.modules.organizations.service import (
    add_membership,
    create_organization,
    get_organization,
    list_organization_members,
    list_user_organizations,
    remove_membership,
    update_membership_role,
    update_organization,
)
from app.modules.users.models import User

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post(
    "",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user_organization(
    payload: OrganizationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Organization:
    """Create an organization owned by the authenticated user."""
    return create_organization(db, current_user.id, payload)


@router.get(
    "",
    response_model=list[OrganizationResponse],
    status_code=status.HTTP_200_OK,
)
def list_my_organizations(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[Organization]:
    """List organizations in which the authenticated user holds a membership."""
    return list_user_organizations(db, current_user.id)


@router.get(
    "/{organization_id}",
    response_model=OrganizationResponse,
    status_code=status.HTTP_200_OK,
)
def read_organization(
    organization_id: uuid.UUID,
    _membership: Annotated[
        OrganizationMembership,
        Depends(
            require_organization_roles(
                OrganizationRole.OWNER,
                OrganizationRole.ADMIN,
                OrganizationRole.MEMBER,
            )
        ),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> Organization:
    """Retrieve organization details for an authenticated member."""
    return get_organization(db, organization_id)


@router.patch(
    "/{organization_id}",
    response_model=OrganizationResponse,
    status_code=status.HTTP_200_OK,
)
def patch_organization(
    organization_id: uuid.UUID,
    payload: OrganizationUpdate,
    _membership: Annotated[
        OrganizationMembership,
        Depends(require_organization_roles(OrganizationRole.OWNER, OrganizationRole.ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> Organization:
    """Update organization settings for an OWNER or ADMIN member."""
    return update_organization(db, organization_id, payload)


@router.get(
    "/{organization_id}/members",
    response_model=list[MembershipResponse],
    status_code=status.HTTP_200_OK,
)
def read_organization_members(
    organization_id: uuid.UUID,
    _membership: Annotated[
        OrganizationMembership,
        Depends(
            require_organization_roles(
                OrganizationRole.OWNER,
                OrganizationRole.ADMIN,
                OrganizationRole.MEMBER,
            )
        ),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> list[OrganizationMembership]:
    """List memberships for an organization accessible to the authenticated member."""
    return list_organization_members(db, organization_id)


@router.post(
    "/{organization_id}/members",
    response_model=MembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_organization_member(
    organization_id: uuid.UUID,
    payload: MembershipCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    _membership: Annotated[
        OrganizationMembership,
        Depends(require_organization_roles(OrganizationRole.OWNER, OrganizationRole.ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> OrganizationMembership:
    """Add an active user to an organization (OWNER adds ADMIN/MEMBER; ADMIN adds MEMBER)."""
    return add_membership(
        db,
        organization_id,
        payload,
        actor_user_id=current_user.id,
    )


@router.patch(
    "/{organization_id}/members/{user_id}",
    response_model=MembershipResponse,
    status_code=status.HTTP_200_OK,
)
def patch_organization_member_role(
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: MembershipRoleUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    _membership: Annotated[
        OrganizationMembership,
        Depends(require_organization_roles(OrganizationRole.OWNER)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> OrganizationMembership:
    """Update a member's organization role (OWNER-only)."""
    return update_membership_role(
        db,
        organization_id,
        user_id,
        payload,
        actor_user_id=current_user.id,
    )


@router.delete(
    "/{organization_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_organization_member(
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    _membership: Annotated[
        OrganizationMembership,
        Depends(require_organization_roles(OrganizationRole.OWNER, OrganizationRole.ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Remove an organization membership (OWNER removes ADMIN/MEMBER; ADMIN removes MEMBER)."""
    remove_membership(
        db,
        organization_id,
        user_id,
        actor_user_id=current_user.id,
    )
