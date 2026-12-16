"""Focused unit tests for the organization and membership service layer."""

import uuid
from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import hash_password
from app.db.base import Base, Organization, OrganizationMembership, User
from app.modules.organizations.models import OrganizationRole
from app.modules.organizations.schemas import (
    MembershipCreate,
    MembershipRoleUpdate,
    OrganizationCreate,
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


@pytest.fixture
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    """Provide an in-memory SQLite sessionmaker with foreign-key enforcement."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    try:
        yield TestingSessionLocal
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def db_session(db_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Provide a database session bound to the SQLite test database."""
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


def _create_user(
    db: Session,
    *,
    email: str,
    full_name: str = "Test User",
    is_active: bool = True,
) -> User:
    user = User(
        full_name=full_name,
        email=email,
        hashed_password=hash_password("StrongPassword!123"),
        is_active=is_active,
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_create_organization_creates_single_owner_membership(db_session: Session) -> None:
    """Creating an organization creates exactly one OWNER membership for its creator."""
    creator = _create_user(db_session, email="owner@example.com")

    org = create_organization(
        db_session,
        creator.id,
        OrganizationCreate(name="  Acme Security  ", slug="  Acme-Sec  "),
    )

    assert org.name == "Acme Security"
    assert org.slug == "acme-sec"
    assert org.created_by == creator.id

    memberships = list(
        db_session.scalars(
            select(OrganizationMembership).where(OrganizationMembership.organization_id == org.id)
        ).all()
    )
    assert len(memberships) == 1
    assert memberships[0].user_id == creator.id
    assert memberships[0].role == OrganizationRole.OWNER


def test_create_organization_rolls_back_atomically_on_membership_failure(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If creating the OWNER membership fails, the Organization row is rolled back too."""
    creator = _create_user(db_session, email="atomic@example.com")

    def _fail_membership(*_args, **_kwargs) -> None:
        raise IntegrityError("INSERT INTO organization_memberships", {}, Exception("boom"))

    monkeypatch.setattr(
        "app.modules.organizations.service.OrganizationMembership",
        _fail_membership,
    )

    with pytest.raises(IntegrityError):
        create_organization(
            db_session,
            creator.id,
            OrganizationCreate(name="Rollback Org", slug="rollback-org"),
        )

    assert (
        db_session.scalar(select(Organization).where(Organization.slug == "rollback-org")) is None
    )
    assert list(db_session.scalars(select(OrganizationMembership)).all()) == []


def test_create_organization_rejects_duplicate_slug_and_concurrent_conflict(
    db_session: Session,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Duplicate slugs raise ConflictError both on pre-check and concurrent commit conflict."""
    alice = _create_user(db_session, email="alice@example.com")
    bob = _create_user(db_session, email="bob@example.com")

    create_organization(
        db_session,
        alice.id,
        OrganizationCreate(name="First Org", slug="shared-slug"),
    )

    with pytest.raises(ConflictError):
        create_organization(
            db_session,
            bob.id,
            OrganizationCreate(name="Second Org", slug="shared-slug"),
        )

    # Simulate a concurrent commit after the pre-check passed in another session.
    concurrent_session = db_session_factory()
    try:
        original_flush = db_session.flush

        def _flush_with_concurrent_insert(*args, **kwargs) -> None:
            if not getattr(_flush_with_concurrent_insert, "inserted", False):
                _flush_with_concurrent_insert.inserted = True
                concurrent_org = Organization(
                    name="Winner Org",
                    slug="race-slug",
                    created_by=alice.id,
                )
                concurrent_session.add(concurrent_org)
                concurrent_session.flush()
                concurrent_session.add(
                    OrganizationMembership(
                        organization_id=concurrent_org.id,
                        user_id=alice.id,
                        role=OrganizationRole.OWNER,
                    )
                )
                concurrent_session.commit()
            original_flush(*args, **kwargs)

        monkeypatch.setattr(db_session, "flush", _flush_with_concurrent_insert)

        with pytest.raises(ConflictError):
            create_organization(
                db_session,
                bob.id,
                OrganizationCreate(name="Loser Org", slug="race-slug"),
            )

        assert (
            db_session.scalar(select(Organization).where(Organization.name == "Loser Org")) is None
        )
    finally:
        concurrent_session.close()


def test_get_and_update_missing_organization_raise_not_found(db_session: Session) -> None:
    """Getting or updating a nonexistent organization raises NotFoundError."""
    missing_id = uuid.uuid4()

    with pytest.raises(NotFoundError):
        get_organization(db_session, missing_id)

    with pytest.raises(NotFoundError):
        update_organization(db_session, missing_id, OrganizationUpdate(name="Updated"))


def test_update_organization_preserves_omitted_fields_and_handles_slug_conflicts(
    db_session: Session,
) -> None:
    """Partial updates leave omitted fields untouched and enforce slug uniqueness."""
    creator = _create_user(db_session, email="updater@example.com")
    org1 = create_organization(
        db_session,
        creator.id,
        OrganizationCreate(name="Org One", slug="org-one"),
    )
    org2 = create_organization(
        db_session,
        creator.id,
        OrganizationCreate(name="Org Two", slug="org-two"),
    )

    updated_name = update_organization(
        db_session,
        org1.id,
        OrganizationUpdate(name="  Org One Renamed  "),
    )
    assert updated_name.name == "Org One Renamed"
    assert updated_name.slug == "org-one"

    updated_slug = update_organization(
        db_session,
        org1.id,
        OrganizationUpdate(slug="org-one-new"),
    )
    assert updated_slug.name == "Org One Renamed"
    assert updated_slug.slug == "org-one-new"

    same_slug = update_organization(
        db_session,
        org1.id,
        OrganizationUpdate(slug="org-one-new"),
    )
    assert same_slug.slug == "org-one-new"

    with pytest.raises(ConflictError):
        update_organization(db_session, org1.id, OrganizationUpdate(slug=org2.slug))

    reloaded = get_organization(db_session, org1.id)
    assert reloaded.name == "Org One Renamed"
    assert reloaded.slug == "org-one-new"


def test_list_user_organizations_enforces_membership_scope(db_session: Session) -> None:
    """Listing organizations returns only organizations where the user holds a membership."""
    alice = _create_user(db_session, email="alice-list@example.com")
    bob = _create_user(db_session, email="bob-list@example.com")
    charlie = _create_user(db_session, email="charlie-list@example.com")

    org_alice = create_organization(
        db_session,
        alice.id,
        OrganizationCreate(name="Alice Org", slug="alice-org"),
    )
    org_shared = create_organization(
        db_session,
        bob.id,
        OrganizationCreate(name="Shared Org", slug="shared-org"),
    )
    org_bob_only = create_organization(
        db_session,
        bob.id,
        OrganizationCreate(name="Bob Only", slug="bob-only"),
    )
    add_membership(
        db_session,
        org_shared.id,
        MembershipCreate(user_id=alice.id, role=OrganizationRole.MEMBER),
        actor_user_id=bob.id,
    )

    alice_orgs = list_user_organizations(db_session, alice.id)
    assert {org.id for org in alice_orgs} == {org_alice.id, org_shared.id}
    assert org_bob_only.id not in {org.id for org in alice_orgs}

    bob_orgs = list_user_organizations(db_session, bob.id)
    assert {org.id for org in bob_orgs} == {org_shared.id, org_bob_only.id}

    assert list_user_organizations(db_session, charlie.id) == []


def test_add_membership_supports_admin_and_member_and_rejects_invalid_cases(
    db_session: Session,
) -> None:
    """add_membership supports ADMIN/MEMBER and blocks OWNER, missing/inactive users, and dupes."""
    owner = _create_user(db_session, email="org-owner@example.com")
    admin_user = _create_user(db_session, email="org-admin@example.com")
    member_user = _create_user(db_session, email="org-member@example.com")
    inactive_user = _create_user(db_session, email="inactive@example.com", is_active=False)

    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Membership Org", slug="membership-org"),
    )

    admin_membership = add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=admin_user.id, role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )
    member_membership = add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=member_user.id, role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )
    assert admin_membership.role == OrganizationRole.ADMIN
    assert member_membership.role == OrganizationRole.MEMBER

    # Bypass Pydantic schema validation to ensure service-layer OWNER guard holds.
    bypassed_owner_payload = MembershipCreate.model_construct(
        user_id=uuid.uuid4(),
        role=OrganizationRole.OWNER,
    )
    with pytest.raises(ConflictError):
        add_membership(db_session, org.id, bypassed_owner_payload, actor_user_id=owner.id)

    with pytest.raises(NotFoundError):
        add_membership(
            db_session,
            uuid.uuid4(),
            MembershipCreate(user_id=admin_user.id, role=OrganizationRole.MEMBER),
            actor_user_id=owner.id,
        )

    with pytest.raises(NotFoundError):
        add_membership(
            db_session,
            org.id,
            MembershipCreate(user_id=uuid.uuid4(), role=OrganizationRole.MEMBER),
            actor_user_id=owner.id,
        )

    with pytest.raises(ConflictError):
        add_membership(
            db_session,
            org.id,
            MembershipCreate(user_id=inactive_user.id, role=OrganizationRole.MEMBER),
            actor_user_id=owner.id,
        )

    with pytest.raises(ConflictError):
        add_membership(
            db_session,
            org.id,
            MembershipCreate(user_id=admin_user.id, role=OrganizationRole.MEMBER),
            actor_user_id=owner.id,
        )


def test_last_owner_and_multi_owner_protection_against_demotion_or_removal(
    db_session: Session,
) -> None:
    """Every OWNER (self, last, or peer) is protected from demotion, OWNER-to-OWNER, and removal."""
    owner1 = _create_user(db_session, email="owner1@example.com")
    owner2 = _create_user(db_session, email="owner2@example.com")
    org = create_organization(
        db_session,
        owner1.id,
        OrganizationCreate(name="Owner Guard Org", slug="owner-guard-org"),
    )

    # Single (last) owner cannot be demoted or removed.
    with pytest.raises(ConflictError):
        update_membership_role(
            db_session,
            org.id,
            owner1.id,
            MembershipRoleUpdate(role=OrganizationRole.ADMIN),
            actor_user_id=owner1.id,
        )
    with pytest.raises(ConflictError):
        remove_membership(db_session, org.id, owner1.id, actor_user_id=owner1.id)

    # Seed a second owner directly at DB level to test >1 owner protections.
    db_session.add(
        OrganizationMembership(
            organization_id=org.id,
            user_id=owner2.id,
            role=OrganizationRole.OWNER,
        )
    )
    db_session.commit()

    # OWNER cannot demote or remove themselves even when another OWNER exists.
    with pytest.raises(ConflictError):
        update_membership_role(
            db_session,
            org.id,
            owner1.id,
            MembershipRoleUpdate(role=OrganizationRole.ADMIN),
            actor_user_id=owner1.id,
        )
    with pytest.raises(ConflictError):
        remove_membership(db_session, org.id, owner1.id, actor_user_id=owner1.id)

    # OWNER cannot demote, change OWNER->OWNER, or remove another OWNER.
    with pytest.raises(ConflictError):
        update_membership_role(
            db_session,
            org.id,
            owner2.id,
            MembershipRoleUpdate(role=OrganizationRole.ADMIN),
            actor_user_id=owner1.id,
        )
    with pytest.raises(ConflictError):
        update_membership_role(
            db_session,
            org.id,
            owner2.id,
            MembershipRoleUpdate(role=OrganizationRole.OWNER),
            actor_user_id=owner1.id,
        )
    with pytest.raises(ConflictError):
        update_membership_role(
            db_session,
            org.id,
            owner1.id,
            MembershipRoleUpdate(role=OrganizationRole.OWNER),
            actor_user_id=owner1.id,
        )
    with pytest.raises(ConflictError):
        remove_membership(db_session, org.id, owner2.id, actor_user_id=owner1.id)

    remaining = list(
        db_session.scalars(
            select(OrganizationMembership).where(OrganizationMembership.organization_id == org.id)
        ).all()
    )
    assert {(m.user_id, m.role) for m in remaining} == {
        (owner1.id, OrganizationRole.OWNER),
        (owner2.id, OrganizationRole.OWNER),
    }


def test_non_owner_membership_updates_and_removal_and_owner_promotion_rejection(
    db_session: Session,
) -> None:
    """Non-owner roles update/remove cleanly; ordinary promotion to OWNER is rejected."""
    owner = _create_user(db_session, email="owner-nonowner@example.com")
    member = _create_user(db_session, email="member-nonowner@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Role Ops Org", slug="role-ops-org"),
    )
    other_org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Other Org", slug="other-org"),
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=member.id, role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )

    with pytest.raises(ConflictError):
        update_membership_role(
            db_session,
            org.id,
            member.id,
            MembershipRoleUpdate(role=OrganizationRole.OWNER),
            actor_user_id=owner.id,
        )

    promoted_admin = update_membership_role(
        db_session,
        org.id,
        member.id,
        MembershipRoleUpdate(role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )
    assert promoted_admin.role == OrganizationRole.ADMIN

    demoted_member = update_membership_role(
        db_session,
        org.id,
        member.id,
        MembershipRoleUpdate(role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )
    assert demoted_member.role == OrganizationRole.MEMBER

    # Tenant scoping: member belongs to org, not other_org.
    with pytest.raises(NotFoundError):
        update_membership_role(
            db_session,
            other_org.id,
            member.id,
            MembershipRoleUpdate(role=OrganizationRole.ADMIN),
            actor_user_id=owner.id,
        )
    with pytest.raises(NotFoundError):
        remove_membership(db_session, other_org.id, member.id, actor_user_id=owner.id)

    remove_membership(db_session, org.id, member.id, actor_user_id=owner.id)
    assert (
        db_session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == member.id,
            )
        )
        is None
    )


def test_transaction_rollback_on_unexpected_commit_error(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unexpected database commit errors trigger rollback without persisting partial mutations."""
    owner = _create_user(db_session, email="rollback-commit@example.com")
    member = _create_user(db_session, email="rollback-member@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Original Name", slug="original-slug"),
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=member.id, role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )

    def _failing_commit() -> None:
        raise OperationalError("COMMIT", {}, Exception("simulated db error"))

    monkeypatch.setattr(db_session, "commit", _failing_commit)

    with pytest.raises(OperationalError):
        update_organization(db_session, org.id, OrganizationUpdate(name="Should Rollback"))

    with pytest.raises(OperationalError):
        update_membership_role(
            db_session,
            org.id,
            member.id,
            MembershipRoleUpdate(role=OrganizationRole.ADMIN),
            actor_user_id=owner.id,
        )

    with pytest.raises(OperationalError):
        remove_membership(db_session, org.id, member.id, actor_user_id=owner.id)

    monkeypatch.undo()
    reloaded_org = get_organization(db_session, org.id)
    assert reloaded_org.name == "Original Name"
    reloaded_membership = db_session.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org.id,
            OrganizationMembership.user_id == member.id,
        )
    )
    assert reloaded_membership is not None
    assert reloaded_membership.role == OrganizationRole.MEMBER


def test_create_organization_rejects_missing_or_inactive_creator(db_session: Session) -> None:
    """Creating an organization requires an existing active user."""
    with pytest.raises(NotFoundError):
        create_organization(
            db_session,
            uuid.uuid4(),
            OrganizationCreate(name="Missing Creator", slug="missing-creator"),
        )

    inactive = _create_user(db_session, email="inactive-creator@example.com", is_active=False)
    with pytest.raises(ConflictError):
        create_organization(
            db_session,
            inactive.id,
            OrganizationCreate(name="Inactive Creator", slug="inactive-creator"),
        )


def test_add_membership_handles_concurrent_duplicate_conflict(
    db_session: Session,
    db_session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Concurrent duplicate membership insertion is rolled back and translated to ConflictError."""
    owner = _create_user(db_session, email="race-owner@example.com")
    invitee = _create_user(db_session, email="race-invitee@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Race Membership Org", slug="race-membership-org"),
    )

    concurrent_session = db_session_factory()
    try:
        original_add = db_session.add

        def _add_with_concurrent_membership(instance: object) -> None:
            if (
                isinstance(instance, OrganizationMembership)
                and not getattr(_add_with_concurrent_membership, "inserted", False)
            ):
                _add_with_concurrent_membership.inserted = True
                concurrent_session.add(
                    OrganizationMembership(
                        organization_id=org.id,
                        user_id=invitee.id,
                        role=OrganizationRole.ADMIN,
                    )
                )
                concurrent_session.commit()
            original_add(instance)

        monkeypatch.setattr(db_session, "add", _add_with_concurrent_membership)

        with pytest.raises(ConflictError):
            add_membership(
                db_session,
                org.id,
                MembershipCreate(user_id=invitee.id, role=OrganizationRole.MEMBER),
                actor_user_id=owner.id,
            )
    finally:
        concurrent_session.close()


def test_sqlite_foreign_keys_are_enforced_in_test_fixture(db_session: Session) -> None:
    """Verify SQLite PRAGMA foreign_keys=ON rejects orphan memberships."""
    orphan_membership = OrganizationMembership(
        organization_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        role=OrganizationRole.MEMBER,
    )
    db_session.add(orphan_membership)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_list_organization_members_returns_scoped_deterministic_list(
    db_session: Session,
) -> None:
    """list_organization_members returns ordered org members and rejects missing orgs."""
    owner = _create_user(db_session, email="list-members-owner@example.com")
    admin = _create_user(db_session, email="list-members-admin@example.com")
    member = _create_user(db_session, email="list-members-member@example.com")
    other_user = _create_user(db_session, email="list-members-other@example.com")

    org1 = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="List Org 1", slug="list-org-1"),
    )
    org2 = create_organization(
        db_session,
        other_user.id,
        OrganizationCreate(name="List Org 2", slug="list-org-2"),
    )

    m_admin = add_membership(
        db_session,
        org1.id,
        MembershipCreate(user_id=admin.id, role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )
    m_member = add_membership(
        db_session,
        org1.id,
        MembershipCreate(user_id=member.id, role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )

    members = list_organization_members(db_session, org1.id)
    assert {m.user_id for m in members} == {owner.id, m_admin.user_id, m_member.user_id}
    assert [m.id for m in members] == [
        m.id for m in sorted(members, key=lambda item: (item.joined_at, item.id))
    ]
    assert [m.id for m in list_organization_members(db_session, org1.id)] == [
        m.id for m in members
    ]
    assert all(m.organization_id == org1.id for m in members)
    assert other_user.id not in {m.user_id for m in members}

    org2_members = list_organization_members(db_session, org2.id)
    assert [m.user_id for m in org2_members] == [other_user.id]

    with pytest.raises(NotFoundError):
        list_organization_members(db_session, uuid.uuid4())


def test_admin_membership_management_permissions(db_session: Session) -> None:
    """ADMIN may add/remove MEMBER only; cannot add/remove ADMIN, change roles, or touch OWNER."""
    owner = _create_user(db_session, email="perm-owner@example.com")
    admin1 = _create_user(db_session, email="perm-admin1@example.com")
    admin2 = _create_user(db_session, email="perm-admin2@example.com")
    member1 = _create_user(db_session, email="perm-member1@example.com")
    candidate = _create_user(db_session, email="perm-candidate@example.com")

    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Permission Org", slug="permission-org"),
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=admin1.id, role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=admin2.id, role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=member1.id, role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )

    # ADMIN can add MEMBER.
    added_member = add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=candidate.id, role=OrganizationRole.MEMBER),
        actor_user_id=admin1.id,
    )
    assert added_member.role == OrganizationRole.MEMBER

    # ADMIN cannot add ADMIN.
    extra_admin = _create_user(db_session, email="perm-extra-admin@example.com")
    with pytest.raises(ForbiddenError):
        add_membership(
            db_session,
            org.id,
            MembershipCreate(user_id=extra_admin.id, role=OrganizationRole.ADMIN),
            actor_user_id=admin1.id,
        )

    # ADMIN cannot promote MEMBER or demote ADMIN or modify OWNER.
    with pytest.raises(ForbiddenError):
        update_membership_role(
            db_session,
            org.id,
            member1.id,
            MembershipRoleUpdate(role=OrganizationRole.ADMIN),
            actor_user_id=admin1.id,
        )
    with pytest.raises(ForbiddenError):
        update_membership_role(
            db_session,
            org.id,
            admin2.id,
            MembershipRoleUpdate(role=OrganizationRole.MEMBER),
            actor_user_id=admin1.id,
        )
    with pytest.raises(ForbiddenError):
        update_membership_role(
            db_session,
            org.id,
            owner.id,
            MembershipRoleUpdate(role=OrganizationRole.MEMBER),
            actor_user_id=admin1.id,
        )

    # ADMIN cannot remove themselves, another ADMIN, or OWNER.
    with pytest.raises(ForbiddenError):
        remove_membership(db_session, org.id, admin1.id, actor_user_id=admin1.id)
    with pytest.raises(ForbiddenError):
        remove_membership(db_session, org.id, admin2.id, actor_user_id=admin1.id)
    with pytest.raises(ForbiddenError):
        remove_membership(db_session, org.id, owner.id, actor_user_id=admin1.id)

    assert (
        db_session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == admin1.id,
            )
        )
        is not None
    )

    # ADMIN can remove MEMBER.
    remove_membership(db_session, org.id, candidate.id, actor_user_id=admin1.id)
    assert (
        db_session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == candidate.id,
            )
        )
        is None
    )

    # OWNER can remove ADMIN.
    remove_membership(db_session, org.id, admin2.id, actor_user_id=owner.id)
    assert (
        db_session.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == admin2.id,
            )
        )
        is None
    )


def test_member_non_member_and_inactive_actor_cannot_manage_memberships(
    db_session: Session,
) -> None:
    """MEMBER, non-member, and inactive actor receive ForbiddenError on membership mutations."""
    owner = _create_user(db_session, email="actor-owner@example.com")
    member = _create_user(db_session, email="actor-member@example.com")
    outsider = _create_user(db_session, email="actor-outsider@example.com")
    inactive_admin = _create_user(db_session, email="actor-inactive@example.com")
    target = _create_user(db_session, email="actor-target@example.com")

    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Actor Guard Org", slug="actor-guard-org"),
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=member.id, role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=inactive_admin.id, role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )
    inactive_admin.is_active = False
    db_session.commit()

    for forbidden_actor_id in (member.id, outsider.id, inactive_admin.id):
        with pytest.raises(ForbiddenError):
            add_membership(
                db_session,
                org.id,
                MembershipCreate(user_id=target.id, role=OrganizationRole.MEMBER),
                actor_user_id=forbidden_actor_id,
            )
        with pytest.raises(ForbiddenError):
            update_membership_role(
                db_session,
                org.id,
                member.id,
                MembershipRoleUpdate(role=OrganizationRole.ADMIN),
                actor_user_id=forbidden_actor_id,
            )
        with pytest.raises(ForbiddenError):
            remove_membership(
                db_session,
                org.id,
                member.id,
                actor_user_id=forbidden_actor_id,
            )
