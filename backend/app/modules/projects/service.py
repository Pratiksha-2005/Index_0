"""Project management service layer for INDEX_0."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.modules.organizations.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
)
from app.modules.projects.models import Project
from app.modules.projects.schemas import ProjectCreate, ProjectUpdate
from app.modules.users.models import User

_READ_ROLES = frozenset(
    {OrganizationRole.OWNER, OrganizationRole.ADMIN, OrganizationRole.MEMBER}
)
_WRITE_ROLES = frozenset({OrganizationRole.OWNER, OrganizationRole.ADMIN})


def _ensure_organization_exists(db: Session, organization_id: uuid.UUID) -> None:
    org_id = db.scalar(select(Organization.id).where(Organization.id == organization_id))
    if org_id is None:
        raise NotFoundError("Organization not found.")


def _lock_organization_for_update(db: Session, organization_id: uuid.UUID) -> Organization:
    """Acquire a parent-organization lock before checking or mutating child projects."""
    organization = db.scalar(
        select(Organization)
        .where(Organization.id == organization_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if organization is None:
        db.rollback()
        raise NotFoundError("Organization not found.")
    return organization


def _require_actor_membership(
    db: Session,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    *,
    allowed_roles: frozenset[OrganizationRole],
    for_update: bool,
) -> OrganizationMembership:
    stmt = (
        select(OrganizationMembership, User.is_active)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == actor_user_id,
        )
        .execution_options(populate_existing=True)
    )
    if for_update:
        stmt = stmt.with_for_update()

    row = db.execute(stmt).one_or_none()
    if row is None:
        if for_update:
            db.rollback()
        raise ForbiddenError("You do not have access to this organization.")

    membership, is_active = row
    if not is_active:
        if for_update:
            db.rollback()
        raise ForbiddenError("Inactive users cannot access organization projects.")

    if membership.role not in allowed_roles:
        if for_update:
            db.rollback()
        raise ForbiddenError("Insufficient organization permissions for this project operation.")

    return membership


def _get_project_for_update(
    db: Session,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project:
    project = db.scalar(
        select(Project)
        .where(
            Project.id == project_id,
            Project.organization_id == organization_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if project is None:
        db.rollback()
        raise NotFoundError("Project not found.")
    return project


def _normalize_optional_description(description: str | None) -> str | None:
    if description is None:
        return None
    cleaned = description.strip()
    return cleaned or None


def create_project(
    db: Session,
    organization_id: uuid.UUID,
    payload: ProjectCreate,
    *,
    actor_user_id: uuid.UUID,
) -> Project:
    """Create a project inside organization_id for an active OWNER or ADMIN."""
    _lock_organization_for_update(db, organization_id)
    _require_actor_membership(
        db,
        organization_id,
        actor_user_id,
        allowed_roles=_WRITE_ROLES,
        for_update=True,
    )

    name = payload.name.strip()
    if not name:
        db.rollback()
        raise ValueError("Project name must not be blank.")

    project = Project(
        organization_id=organization_id,
        name=name,
        description=_normalize_optional_description(payload.description),
    )
    try:
        db.add(project)
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(project)
    return project


def list_projects(
    db: Session,
    organization_id: uuid.UUID,
    *,
    actor_user_id: uuid.UUID,
) -> list[Project]:
    """List projects scoped to organization_id for an active organization member."""
    _ensure_organization_exists(db, organization_id)
    _require_actor_membership(
        db,
        organization_id,
        actor_user_id,
        allowed_roles=_READ_ROLES,
        for_update=False,
    )

    stmt = (
        select(Project)
        .where(Project.organization_id == organization_id)
        .order_by(Project.created_at.asc(), Project.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_project(
    db: Session,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    *,
    actor_user_id: uuid.UUID,
) -> Project:
    """Retrieve a single project scoped to organization_id for an active member."""
    _ensure_organization_exists(db, organization_id)
    _require_actor_membership(
        db,
        organization_id,
        actor_user_id,
        allowed_roles=_READ_ROLES,
        for_update=False,
    )

    project = db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.organization_id == organization_id,
        )
    )
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def update_project(
    db: Session,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    *,
    actor_user_id: uuid.UUID,
) -> Project:
    """Partially update a project scoped to organization_id for an active OWNER or ADMIN."""
    _lock_organization_for_update(db, organization_id)
    _require_actor_membership(
        db,
        organization_id,
        actor_user_id,
        allowed_roles=_WRITE_ROLES,
        for_update=True,
    )
    project = _get_project_for_update(db, organization_id, project_id)

    if "name" in payload.model_fields_set:
        if payload.name is None:
            db.rollback()
            raise ValueError("Project name cannot be null.")
        cleaned_name = payload.name.strip()
        if not cleaned_name:
            db.rollback()
            raise ValueError("Project name must not be blank.")
        project.name = cleaned_name

    if "description" in payload.model_fields_set:
        project.description = _normalize_optional_description(payload.description)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(project)
    return project


def delete_project(
    db: Session,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    *,
    actor_user_id: uuid.UUID,
) -> None:
    """Delete a project scoped to organization_id for an active OWNER or ADMIN."""
    _lock_organization_for_update(db, organization_id)
    _require_actor_membership(
        db,
        organization_id,
        actor_user_id,
        allowed_roles=_WRITE_ROLES,
        for_update=True,
    )
    project = _get_project_for_update(db, organization_id, project_id)

    try:
        db.delete(project)
        db.commit()
    except Exception:
        db.rollback()
        raise
