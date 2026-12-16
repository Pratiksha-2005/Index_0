"""Focused unit tests for the project management service layer."""

import uuid
from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.security import hash_password
from app.db.base import Base, Project, User
from app.modules.organizations.models import OrganizationRole
from app.modules.organizations.schemas import MembershipCreate, OrganizationCreate
from app.modules.organizations.service import add_membership, create_organization
from app.modules.projects.schemas import ProjectCreate, ProjectUpdate
from app.modules.projects.service import (
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)


@pytest.fixture
def db_env() -> Generator[tuple[Session, list[str]], None, None]:
    """Provide an in-memory SQLite session (FKs on) and executed SQL log."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    executed_sql: list[str] = []

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine, "before_cursor_execute")
    def _record_sql(_conn, _cursor, statement: str, *_args) -> None:
        executed_sql.append(statement)

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session, executed_sql
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def db_session(db_env: tuple[Session, list[str]]) -> Session:
    """Provide a synchronous SQLite Session."""
    return db_env[0]


def _create_user(
    db: Session,
    *,
    email: str,
    is_active: bool = True,
) -> User:
    user = User(
        full_name="Test User",
        email=email,
        hashed_password=hash_password("StrongPassword!123"),
        is_active=is_active,
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_owner_and_admin_project_crud_lifecycle(db_session: Session) -> None:
    """OWNER and ADMIN can create, list, retrieve, update, and delete organization projects."""
    owner = _create_user(db_session, email="proj-owner@example.com")
    admin = _create_user(db_session, email="proj-admin@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Projects Org", slug="projects-org"),
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=admin.id, role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )

    p1 = create_project(
        db_session,
        org.id,
        ProjectCreate(name="  Core Backend  ", description="  API & engines  "),
        actor_user_id=owner.id,
    )
    p2 = create_project(
        db_session,
        org.id,
        ProjectCreate(name="Web Control Plane", description=None),
        actor_user_id=admin.id,
    )

    assert p1.organization_id == org.id
    assert p1.name == "Core Backend"
    assert p1.description == "API & engines"
    assert p1.created_at is not None

    listed = list_projects(db_session, org.id, actor_user_id=owner.id)
    assert {item.id for item in listed} == {p1.id, p2.id}
    assert [item.id for item in listed] == [
        item.id for item in sorted(listed, key=lambda p: (p.created_at, p.id))
    ]

    fetched = get_project(db_session, org.id, p1.id, actor_user_id=admin.id)
    assert fetched.id == p1.id

    updated_by_admin = update_project(
        db_session,
        org.id,
        p1.id,
        ProjectUpdate(name="  Core API  "),
        actor_user_id=admin.id,
    )
    assert updated_by_admin.name == "Core API"
    assert updated_by_admin.description == "API & engines"

    delete_project(db_session, org.id, p2.id, actor_user_id=admin.id)
    assert db_session.scalar(select(Project).where(Project.id == p2.id)) is None

    delete_project(db_session, org.id, p1.id, actor_user_id=owner.id)
    assert list_projects(db_session, org.id, actor_user_id=owner.id) == []


def test_member_has_read_only_project_access(db_session: Session) -> None:
    """MEMBER can list and retrieve projects, but receives ForbiddenError on mutations."""
    owner = _create_user(db_session, email="ro-owner@example.com")
    member = _create_user(db_session, email="ro-member@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Read Only Org", slug="read-only-org"),
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=member.id, role=OrganizationRole.MEMBER),
        actor_user_id=owner.id,
    )
    project = create_project(
        db_session,
        org.id,
        ProjectCreate(name="Visible Project", description="Inspectable"),
        actor_user_id=owner.id,
    )

    assert [p.id for p in list_projects(db_session, org.id, actor_user_id=member.id)] == [
        project.id
    ]
    assert get_project(db_session, org.id, project.id, actor_user_id=member.id).id == project.id

    with pytest.raises(ForbiddenError):
        create_project(
            db_session,
            org.id,
            ProjectCreate(name="Forbidden Create"),
            actor_user_id=member.id,
        )
    with pytest.raises(ForbiddenError):
        update_project(
            db_session,
            org.id,
            project.id,
            ProjectUpdate(name="Forbidden Update"),
            actor_user_id=member.id,
        )
    with pytest.raises(ForbiddenError):
        delete_project(
            db_session,
            org.id,
            project.id,
            actor_user_id=member.id,
        )

    assert get_project(db_session, org.id, project.id, actor_user_id=owner.id).name == (
        "Visible Project"
    )


def test_nonmember_inactive_actor_and_missing_organization_rejected(
    db_session: Session,
) -> None:
    """Nonmembers and inactive members receive ForbiddenError; missing org returns NotFoundError."""
    owner = _create_user(db_session, email="sec-owner@example.com")
    outsider = _create_user(db_session, email="sec-outsider@example.com")
    inactive_admin = _create_user(db_session, email="sec-inactive-admin@example.com")

    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Guarded Org", slug="guarded-org"),
    )
    add_membership(
        db_session,
        org.id,
        MembershipCreate(user_id=inactive_admin.id, role=OrganizationRole.ADMIN),
        actor_user_id=owner.id,
    )
    project = create_project(
        db_session,
        org.id,
        ProjectCreate(name="Guarded Project"),
        actor_user_id=owner.id,
    )

    inactive_admin.is_active = False
    db_session.commit()

    for blocked_actor_id in (outsider.id, inactive_admin.id):
        with pytest.raises(ForbiddenError):
            create_project(
                db_session,
                org.id,
                ProjectCreate(name="Blocked"),
                actor_user_id=blocked_actor_id,
            )
        with pytest.raises(ForbiddenError):
            list_projects(db_session, org.id, actor_user_id=blocked_actor_id)
        with pytest.raises(ForbiddenError):
            get_project(db_session, org.id, project.id, actor_user_id=blocked_actor_id)
        with pytest.raises(ForbiddenError):
            update_project(
                db_session,
                org.id,
                project.id,
                ProjectUpdate(name="Blocked"),
                actor_user_id=blocked_actor_id,
            )
        with pytest.raises(ForbiddenError):
            delete_project(
                db_session,
                org.id,
                project.id,
                actor_user_id=blocked_actor_id,
            )

    missing_org_id = uuid.uuid4()
    for fn in (
        lambda: create_project(
            db_session, missing_org_id, ProjectCreate(name="Missing"), actor_user_id=owner.id
        ),
        lambda: list_projects(db_session, missing_org_id, actor_user_id=owner.id),
        lambda: get_project(db_session, missing_org_id, project.id, actor_user_id=owner.id),
        lambda: update_project(
            db_session,
            missing_org_id,
            project.id,
            ProjectUpdate(name="Missing"),
            actor_user_id=owner.id,
        ),
        lambda: delete_project(
            db_session, missing_org_id, project.id, actor_user_id=owner.id
        ),
    ):
        with pytest.raises(NotFoundError):
            fn()


def test_cross_organization_project_access_returns_not_found(db_session: Session) -> None:
    """Projects belonging to Org B cannot be listed, read, updated, or deleted via Org A."""
    alice = _create_user(db_session, email="tenant-alice@example.com")
    bob = _create_user(db_session, email="tenant-bob@example.com")

    org_a = create_organization(
        db_session,
        alice.id,
        OrganizationCreate(name="Tenant A", slug="tenant-a"),
    )
    org_b = create_organization(
        db_session,
        bob.id,
        OrganizationCreate(name="Tenant B", slug="tenant-b"),
    )

    project_a = create_project(
        db_session,
        org_a.id,
        ProjectCreate(name="Alpha Project"),
        actor_user_id=alice.id,
    )
    project_b = create_project(
        db_session,
        org_b.id,
        ProjectCreate(name="Beta Secret", description="Confidential"),
        actor_user_id=bob.id,
    )

    assert [p.id for p in list_projects(db_session, org_a.id, actor_user_id=alice.id)] == [
        project_a.id
    ]

    with pytest.raises(NotFoundError):
        get_project(db_session, org_a.id, project_b.id, actor_user_id=alice.id)
    with pytest.raises(NotFoundError):
        update_project(
            db_session,
            org_a.id,
            project_b.id,
            ProjectUpdate(name="Tampered"),
            actor_user_id=alice.id,
        )
    with pytest.raises(NotFoundError):
        delete_project(db_session, org_a.id, project_b.id, actor_user_id=alice.id)

    reloaded_b = get_project(db_session, org_b.id, project_b.id, actor_user_id=bob.id)
    assert reloaded_b.name == "Beta Secret"
    assert reloaded_b.description == "Confidential"


def test_update_project_preserves_omitted_fields_and_clears_explicit_null_description(
    db_session: Session,
) -> None:
    """ProjectUpdate keeps omitted fields intact and clears description when null."""
    owner = _create_user(db_session, email="patch-owner@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Patch Org", slug="patch-org"),
    )
    project = create_project(
        db_session,
        org.id,
        ProjectCreate(name="Initial Name", description="Initial Description"),
        actor_user_id=owner.id,
    )

    name_only = update_project(
        db_session,
        org.id,
        project.id,
        ProjectUpdate(name="  Updated Name  "),
        actor_user_id=owner.id,
    )
    assert name_only.name == "Updated Name"
    assert name_only.description == "Initial Description"

    desc_only = update_project(
        db_session,
        org.id,
        project.id,
        ProjectUpdate(description="  New Description  "),
        actor_user_id=owner.id,
    )
    assert desc_only.name == "Updated Name"
    assert desc_only.description == "New Description"

    cleared_desc = update_project(
        db_session,
        org.id,
        project.id,
        ProjectUpdate.model_validate({"description": None}),
        actor_user_id=owner.id,
    )
    assert cleared_desc.name == "Updated Name"
    assert cleared_desc.description is None


def test_transaction_rollback_on_failed_project_mutations(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Commit errors trigger rollback so partial or deleted project states are never persisted."""
    owner = _create_user(db_session, email="rollback-owner@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Rollback Org", slug="rollback-proj-org"),
    )
    existing = create_project(
        db_session,
        org.id,
        ProjectCreate(name="Stable Project", description="Keep Me"),
        actor_user_id=owner.id,
    )

    def _failing_commit() -> None:
        raise OperationalError("COMMIT", {}, Exception("simulated commit failure"))

    monkeypatch.setattr(db_session, "commit", _failing_commit)

    with pytest.raises(OperationalError):
        create_project(
            db_session,
            org.id,
            ProjectCreate(name="Should Rollback"),
            actor_user_id=owner.id,
        )

    with pytest.raises(OperationalError):
        update_project(
            db_session,
            org.id,
            existing.id,
            ProjectUpdate(name="Corrupted Name", description=None),
            actor_user_id=owner.id,
        )

    with pytest.raises(OperationalError):
        delete_project(
            db_session,
            org.id,
            existing.id,
            actor_user_id=owner.id,
        )

    monkeypatch.undo()

    all_projects = list_projects(db_session, org.id, actor_user_id=owner.id)
    assert len(all_projects) == 1
    assert all_projects[0].id == existing.id
    assert all_projects[0].name == "Stable Project"
    assert all_projects[0].description == "Keep Me"


def test_parent_organization_locked_before_project_and_fk_enforced(
    db_env: tuple[Session, list[str]],
) -> None:
    """Mutations query/lock parent organization before child project rows, and FKs apply."""
    db_session, executed_sql = db_env
    owner = _create_user(db_session, email="lock-owner@example.com")
    org = create_organization(
        db_session,
        owner.id,
        OrganizationCreate(name="Lock Order Org", slug="lock-order-org"),
    )
    project = create_project(
        db_session,
        org.id,
        ProjectCreate(name="Lock Order Project"),
        actor_user_id=owner.id,
    )

    # Verify update_project acquires Organization -> OrganizationMembership -> Project order.
    executed_sql.clear()
    update_project(
        db_session,
        org.id,
        project.id,
        ProjectUpdate(name="Updated Under Lock"),
        actor_user_id=owner.id,
    )
    org_select_idx = next(
        i for i, sql in enumerate(executed_sql) if "FROM organizations" in sql
    )
    member_select_idx = next(
        i for i, sql in enumerate(executed_sql) if "FROM organization_memberships" in sql
    )
    proj_select_idx = next(
        i for i, sql in enumerate(executed_sql) if "FROM projects" in sql
    )
    assert org_select_idx < member_select_idx < proj_select_idx

    # Verify delete_project acquires Organization -> OrganizationMembership -> Project order.
    executed_sql.clear()
    delete_project(db_session, org.id, project.id, actor_user_id=owner.id)
    org_del_idx = next(
        i for i, sql in enumerate(executed_sql) if "FROM organizations" in sql
    )
    member_del_idx = next(
        i for i, sql in enumerate(executed_sql) if "FROM organization_memberships" in sql
    )
    proj_del_idx = next(
        i for i, sql in enumerate(executed_sql) if "FROM projects" in sql
    )
    assert org_del_idx < member_del_idx < proj_del_idx

    # Verify SQLite PRAGMA foreign_keys=ON enforces projects.organization_id FK.
    orphan = Project(organization_id=uuid.uuid4(), name="Orphan")
    db_session.add(orphan)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
