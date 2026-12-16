"""Organization and membership management service layer."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.organizations.models import (
    Organization,
    OrganizationMembership,
    OrganizationRole,
)
from app.modules.organizations.schemas import (
    MembershipCreate,
    MembershipRoleUpdate,
    OrganizationCreate,
    OrganizationUpdate,
)
from app.modules.users.models import User


def _parse_role(raw_role: OrganizationRole | str) -> OrganizationRole:
    try:
        return OrganizationRole(raw_role)
    except ValueError as exc:
        raise ValueError(f"Unsupported organization role: {raw_role!r}") from exc


def _lock_organization_for_update(db: Session, organization_id: uuid.UUID) -> Organization:
    """Acquire a row-level lock (on supported backends like PostgreSQL) for the organization."""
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


def _get_membership_for_update(
    db: Session,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
) -> OrganizationMembership:
    membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if membership is None:
        db.rollback()
        raise NotFoundError("Organization membership not found.")
    return membership


def _get_active_actor_membership(
    db: Session,
    organization_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> OrganizationMembership:
    """Verify actor is an active user with membership in the target organization."""
    row = db.execute(
        select(OrganizationMembership, User.is_active)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == actor_user_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if row is None:
        db.rollback()
        raise ForbiddenError("You do not have permission to manage organization memberships.")

    actor_membership, is_active = row
    if not is_active:
        db.rollback()
        raise ForbiddenError("Inactive users cannot manage organization memberships.")

    return actor_membership


def _count_owners(db: Session, organization_id: uuid.UUID) -> int:
    count = db.scalar(
        select(func.count(OrganizationMembership.id)).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.role == OrganizationRole.OWNER,
        )
    )
    return int(count or 0)


def _is_slug_unique_violation(
    db: Session,
    exc: IntegrityError,
    slug: str,
    *,
    exclude_org_id: uuid.UUID | None = None,
) -> bool:
    orig = exc.orig
    message = str(orig).lower() if orig is not None else str(exc).lower()
    if "uq_organizations_slug" in message or "organizations.slug" in message:
        return True
    diag = getattr(orig, "diag", None)
    constraint_name = getattr(diag, "constraint_name", None)
    if constraint_name in {"uq_organizations_slug", "organizations_slug_key"}:
        return True

    stmt = select(Organization.id).where(Organization.slug == slug)
    if exclude_org_id is not None:
        stmt = stmt.where(Organization.id != exclude_org_id)
    return db.scalar(stmt) is not None


def _is_membership_unique_violation(
    db: Session,
    exc: IntegrityError,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
) -> bool:
    orig = exc.orig
    message = str(orig).lower() if orig is not None else str(exc).lower()
    if (
        "uq_organization_memberships_organization_id_user_id" in message
        or "organization_memberships.organization_id, organization_memberships.user_id" in message
    ):
        return True
    diag = getattr(orig, "diag", None)
    constraint_name = getattr(diag, "constraint_name", None)
    if constraint_name == "uq_organization_memberships_organization_id_user_id":
        return True

    existing = db.scalar(
        select(OrganizationMembership.id).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user_id,
        )
    )
    return existing is not None


def create_organization(
    db: Session,
    creator_id: uuid.UUID,
    payload: OrganizationCreate,
) -> Organization:
    """Create an organization and its initial OWNER membership in one atomic transaction."""
    creator = db.scalar(select(User).where(User.id == creator_id))
    if creator is None:
        raise NotFoundError("User not found.")
    if not creator.is_active:
        raise ConflictError("Inactive user cannot create an organization.")

    slug = payload.slug.strip().lower()
    existing_org_id = db.scalar(select(Organization.id).where(Organization.slug == slug))
    if existing_org_id is not None:
        raise ConflictError("An organization with this slug already exists.")

    organization = Organization(
        name=payload.name.strip(),
        slug=slug,
        created_by=creator_id,
    )
    try:
        db.add(organization)
        db.flush()

        owner_membership = OrganizationMembership(
            organization_id=organization.id,
            user_id=creator_id,
            role=OrganizationRole.OWNER,
        )
        db.add(owner_membership)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_slug_unique_violation(db, exc, slug):
            raise ConflictError("An organization with this slug already exists.") from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(organization)
    return organization


def get_organization(db: Session, organization_id: uuid.UUID) -> Organization:
    """Retrieve an organization by UUID or raise NotFoundError."""
    organization = db.scalar(select(Organization).where(Organization.id == organization_id))
    if organization is None:
        raise NotFoundError("Organization not found.")
    return organization


def update_organization(
    db: Session,
    organization_id: uuid.UUID,
    payload: OrganizationUpdate,
) -> Organization:
    """Update only fields supplied in OrganizationUpdate while preserving omitted fields."""
    organization = _lock_organization_for_update(db, organization_id)

    target_slug: str | None = None
    if "name" in payload.model_fields_set:
        if payload.name is None:
            db.rollback()
            raise ValueError("Organization name cannot be null.")
        organization.name = payload.name.strip()

    if "slug" in payload.model_fields_set:
        if payload.slug is None:
            db.rollback()
            raise ValueError("Organization slug cannot be null.")
        target_slug = payload.slug.strip().lower()
        if target_slug != organization.slug:
            existing_org_id = db.scalar(
                select(Organization.id).where(
                    Organization.slug == target_slug,
                    Organization.id != organization_id,
                )
            )
            if existing_org_id is not None:
                db.rollback()
                raise ConflictError("An organization with this slug already exists.")
            organization.slug = target_slug

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if target_slug is not None and _is_slug_unique_violation(
            db, exc, target_slug, exclude_org_id=organization_id
        ):
            raise ConflictError("An organization with this slug already exists.") from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(organization)
    return organization


def list_user_organizations(db: Session, user_id: uuid.UUID) -> list[Organization]:
    """Return organizations where user_id holds a membership."""
    stmt = (
        select(Organization)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .where(OrganizationMembership.user_id == user_id)
        .order_by(Organization.created_at.asc(), Organization.id.asc())
    )
    return list(db.scalars(stmt).all())


def list_organization_members(
    db: Session,
    organization_id: uuid.UUID,
) -> list[OrganizationMembership]:
    """Return all memberships for an existing organization in deterministic order."""
    organization_exists = db.scalar(
        select(Organization.id).where(Organization.id == organization_id)
    )
    if organization_exists is None:
        raise NotFoundError("Organization not found.")

    stmt = (
        select(OrganizationMembership)
        .where(OrganizationMembership.organization_id == organization_id)
        .order_by(
            OrganizationMembership.joined_at.asc(),
            OrganizationMembership.id.asc(),
        )
    )
    return list(db.scalars(stmt).all())


def add_membership(
    db: Session,
    organization_id: uuid.UUID,
    payload: MembershipCreate,
    *,
    actor_user_id: uuid.UUID,
) -> OrganizationMembership:
    """Add an active user to an organization with actor role authorization."""
    role = _parse_role(payload.role)
    _lock_organization_for_update(db, organization_id)
    actor_membership = _get_active_actor_membership(db, organization_id, actor_user_id)

    if actor_membership.role == OrganizationRole.MEMBER:
        db.rollback()
        raise ForbiddenError("Organization members cannot add members.")

    if actor_membership.role == OrganizationRole.ADMIN and role != OrganizationRole.MEMBER:
        db.rollback()
        raise ForbiddenError("Organization admins can only add members with the MEMBER role.")

    if role == OrganizationRole.OWNER:
        db.rollback()
        raise ConflictError("Cannot assign OWNER role when adding a member.")

    user = db.scalar(select(User).where(User.id == payload.user_id))
    if user is None:
        db.rollback()
        raise NotFoundError("User not found.")
    if not user.is_active:
        db.rollback()
        raise ConflictError("Inactive user cannot be added to an organization.")

    existing_membership_id = db.scalar(
        select(OrganizationMembership.id).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == payload.user_id,
        )
    )
    if existing_membership_id is not None:
        db.rollback()
        raise ConflictError("User is already a member of this organization.")

    membership = OrganizationMembership(
        organization_id=organization_id,
        user_id=payload.user_id,
        role=role,
    )
    try:
        db.add(membership)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_membership_unique_violation(db, exc, organization_id, payload.user_id):
            raise ConflictError("User is already a member of this organization.") from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(membership)
    return membership


def update_membership_role(
    db: Session,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: MembershipRoleUpdate,
    *,
    actor_user_id: uuid.UUID,
) -> OrganizationMembership:
    """Update an existing organization membership role with OWNER-only authorization."""
    new_role = _parse_role(payload.role)
    _lock_organization_for_update(db, organization_id)
    actor_membership = _get_active_actor_membership(db, organization_id, actor_user_id)

    if actor_membership.role != OrganizationRole.OWNER:
        db.rollback()
        raise ForbiddenError("Only organization owners can change member roles.")

    membership = _get_membership_for_update(db, organization_id, user_id)

    if new_role == OrganizationRole.OWNER:
        db.rollback()
        raise ConflictError("Cannot assign OWNER role through ordinary role updates.")

    if membership.role == OrganizationRole.OWNER:
        if _count_owners(db, organization_id) <= 1:
            db.rollback()
            raise ConflictError("Cannot demote the last owner of an organization.")
        if user_id == actor_user_id:
            db.rollback()
            raise ConflictError("Owners cannot demote their own OWNER membership.")
        db.rollback()
        raise ConflictError("Cannot demote an organization OWNER through ordinary role updates.")

    if user_id == actor_user_id:
        db.rollback()
        raise ConflictError("Users cannot modify their own membership role.")

    membership.role = new_role
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(membership)
    return membership


def remove_membership(
    db: Session,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    actor_user_id: uuid.UUID,
) -> None:
    """Remove an organization membership while enforcing actor permissions and owner invariants."""
    _lock_organization_for_update(db, organization_id)
    actor_membership = _get_active_actor_membership(db, organization_id, actor_user_id)

    if actor_membership.role == OrganizationRole.MEMBER:
        db.rollback()
        raise ForbiddenError("Organization members cannot remove members.")

    membership = _get_membership_for_update(db, organization_id, user_id)

    if actor_membership.role == OrganizationRole.ADMIN and (
        user_id == actor_user_id or membership.role != OrganizationRole.MEMBER
    ):
        db.rollback()
        raise ForbiddenError("Organization admins can only remove MEMBER memberships.")

    if membership.role == OrganizationRole.OWNER:
        if _count_owners(db, organization_id) <= 1:
            db.rollback()
            raise ConflictError("Cannot remove the last owner of an organization.")
        if user_id == actor_user_id:
            db.rollback()
            raise ConflictError("Owners cannot remove their own OWNER membership.")
        db.rollback()
        raise ConflictError(
            "Cannot remove an organization OWNER through ordinary membership operations."
        )

    if user_id == actor_user_id:
        db.rollback()
        raise ConflictError("Users cannot remove their own membership.")

    try:
        db.delete(membership)
        db.commit()
    except Exception:
        db.rollback()
        raise
