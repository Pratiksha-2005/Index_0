"""Project CRUD API v1 endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.organizations.dependencies import require_organization_roles
from app.modules.organizations.models import OrganizationMembership, OrganizationRole
from app.modules.projects.models import Project
from app.modules.projects.schemas import ProjectCreate, ProjectResponse, ProjectUpdate
from app.modules.projects.service import (
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)
from app.modules.users.models import User

router = APIRouter(
    prefix="/organizations/{organization_id}/projects",
    tags=["projects"],
)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization_project(
    organization_id: uuid.UUID,
    payload: ProjectCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    _membership: Annotated[
        OrganizationMembership,
        Depends(require_organization_roles(OrganizationRole.OWNER, OrganizationRole.ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> Project:
    """Create a project within the organization for an OWNER or ADMIN."""
    return create_project(
        db,
        organization_id,
        payload,
        actor_user_id=current_user.id,
    )


@router.get(
    "",
    response_model=list[ProjectResponse],
    status_code=status.HTTP_200_OK,
)
def list_organization_projects(
    organization_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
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
) -> list[Project]:
    """List projects belonging to the organization for an authenticated member."""
    return list_projects(
        db,
        organization_id,
        actor_user_id=current_user.id,
    )


@router.get(
    "/{project_id}",
    response_model=ProjectResponse,
    status_code=status.HTTP_200_OK,
)
def read_organization_project(
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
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
) -> Project:
    """Retrieve a single organization project for an authenticated member."""
    return get_project(
        db,
        organization_id,
        project_id,
        actor_user_id=current_user.id,
    )


@router.patch(
    "/{project_id}",
    response_model=ProjectResponse,
    status_code=status.HTTP_200_OK,
)
def patch_organization_project(
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    _membership: Annotated[
        OrganizationMembership,
        Depends(require_organization_roles(OrganizationRole.OWNER, OrganizationRole.ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> Project:
    """Update a project within the organization for an OWNER or ADMIN."""
    return update_project(
        db,
        organization_id,
        project_id,
        payload,
        actor_user_id=current_user.id,
    )


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_organization_project(
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    _membership: Annotated[
        OrganizationMembership,
        Depends(require_organization_roles(OrganizationRole.OWNER, OrganizationRole.ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Delete a project within the organization for an OWNER or ADMIN."""
    delete_project(
        db,
        organization_id,
        project_id,
        actor_user_id=current_user.id,
    )
