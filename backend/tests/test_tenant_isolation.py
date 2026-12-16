"""Cross-tenant isolation and database safety regression tests across Users, Orgs, Projects."""

import uuid
from collections.abc import AsyncGenerator, Generator

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError
from sqlalchemy import create_engine, delete, event, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import ORMExecuteState, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.exceptions import ForbiddenError
from app.core.jwt import TokenType
from app.core.security import create_access_token, hash_password, verify_access_token
from app.db.base import Base, Organization, OrganizationMembership, Project, User
from app.db.redis import get_redis
from app.db.session import get_db
from app.main import app
from app.modules.auth.revocation import revoke_token
from app.modules.organizations.models import OrganizationRole
from app.modules.organizations.schemas import (
    MembershipCreate,
    MembershipRoleUpdate,
    OrganizationCreate,
)
from app.modules.organizations.service import (
    add_membership,
    create_organization,
    remove_membership,
    update_membership_role,
)
from app.modules.projects.schemas import ProjectCreate, ProjectUpdate
from app.modules.projects.service import (
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)

TEST_JWT_SECRET = "isolated-p2e-tenant-isolation-key-32b"


class FakeAsyncRedis:
    """In-memory async Redis test double supporting set/exists and outage simulation."""

    def __init__(self) -> None:
        self.store: dict[str, tuple[str, int | None]] = {}
        self.fail_on_ops: bool = False

    async def set(self, name: str, value: str, *, ex: int | None = None) -> bool:
        if self.fail_on_ops:
            raise RedisError("Simulated Redis unavailability")
        self.store[name] = (value, ex)
        return True

    async def exists(self, *names: str) -> int:
        if self.fail_on_ops:
            raise RedisError("Simulated Redis unavailability")
        return sum(1 for name in names if name in self.store)


@pytest.fixture
def isolation_env(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, sessionmaker[Session], FakeAsyncRedis], None, None]:
    """Provide an isolated FastAPI TestClient, SQLite (FKs on) sessionmaker, and FakeAsyncRedis."""
    monkeypatch.setattr(settings, "APP_SECRET_KEY", TEST_JWT_SECRET)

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
    fake_redis = FakeAsyncRedis()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    async def override_get_redis() -> AsyncGenerator[FakeAsyncRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    try:
        with TestClient(app) as client:
            yield client, TestingSessionLocal, fake_redis
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _seed_user(db: Session, *, email: str, is_active: bool = True) -> uuid.UUID:
    user = User(
        full_name="Tenant User",
        email=email,
        hashed_password=hash_password("StrongPassword!123"),
        is_active=is_active,
        is_verified=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user.id


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def _seed_multi_tenant_fixture(session_factory: sessionmaker[Session]) -> dict[str, uuid.UUID]:
    """Seed two organizations with distinct OWNER, ADMIN, MEMBER, inactive, and outsider users."""
    with session_factory() as db:
        alice_owner = _seed_user(db, email="alice-owner@example.com")
        alice_admin = _seed_user(db, email="alice-admin@example.com")
        alice_member = _seed_user(db, email="alice-member@example.com")
        bob_owner = _seed_user(db, email="bob-owner@example.com")
        bob_member = _seed_user(db, email="bob-member@example.com")
        inactive_admin = _seed_user(db, email="inactive-admin@example.com")
        outsider = _seed_user(db, email="outsider@example.com")

        org_a = create_organization(
            db,
            alice_owner,
            OrganizationCreate(name="Tenant Alpha", slug="tenant-alpha"),
        ).id
        org_b = create_organization(
            db,
            bob_owner,
            OrganizationCreate(name="Tenant Beta", slug="tenant-beta"),
        ).id

        add_membership(
            db,
            org_a,
            MembershipCreate(user_id=alice_admin, role=OrganizationRole.ADMIN),
            actor_user_id=alice_owner,
        )
        add_membership(
            db,
            org_a,
            MembershipCreate(user_id=alice_member, role=OrganizationRole.MEMBER),
            actor_user_id=alice_owner,
        )
        add_membership(
            db,
            org_a,
            MembershipCreate(user_id=inactive_admin, role=OrganizationRole.ADMIN),
            actor_user_id=alice_owner,
        )
        add_membership(
            db,
            org_b,
            MembershipCreate(user_id=bob_member, role=OrganizationRole.MEMBER),
            actor_user_id=bob_owner,
        )

        proj_a = create_project(
            db,
            org_a,
            ProjectCreate(name="Alpha Core", description="Org A project"),
            actor_user_id=alice_owner,
        ).id
        proj_b = create_project(
            db,
            org_b,
            ProjectCreate(name="Beta Secret", description="Org B project"),
            actor_user_id=bob_owner,
        ).id

        # Deactivate user after creating their ADMIN membership to simulate inactive membership.
        inactive_user = db.scalar(select(User).where(User.id == inactive_admin))
        assert inactive_user is not None
        inactive_user.is_active = False
        db.commit()

    return {
        "alice_owner": alice_owner,
        "alice_admin": alice_admin,
        "alice_member": alice_member,
        "bob_owner": bob_owner,
        "bob_member": bob_member,
        "inactive_admin": inactive_admin,
        "outsider": outsider,
        "org_a": org_a,
        "org_b": org_b,
        "proj_a": proj_a,
        "proj_b": proj_b,
    }


def test_organization_and_membership_cross_tenant_isolation_and_spoofing(
    isolation_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """Orgs, memberships, and actor identity stay isolated against cross-tenant and spoof calls."""
    client, session_factory, _ = isolation_env
    ids = _seed_multi_tenant_fixture(session_factory)

    # Org A users only list Org A; Org B users only list Org B; outsider sees none.
    alice_orgs = client.get("/api/v1/organizations", headers=_auth_headers(ids["alice_owner"]))
    assert alice_orgs.status_code == 200
    assert [item["id"] for item in alice_orgs.json()] == [str(ids["org_a"])]

    bob_orgs = client.get("/api/v1/organizations", headers=_auth_headers(ids["bob_member"]))
    assert bob_orgs.status_code == 200
    assert [item["id"] for item in bob_orgs.json()] == [str(ids["org_b"])]

    outsider_orgs = client.get("/api/v1/organizations", headers=_auth_headers(ids["outsider"]))
    assert outsider_orgs.status_code == 200
    assert outsider_orgs.json() == []

    # Org A OWNER cannot access Org B org or membership endpoints (403).
    for method, path, payload in (
        ("GET", f"/api/v1/organizations/{ids['org_b']}", None),
        ("PATCH", f"/api/v1/organizations/{ids['org_b']}", {"name": "Hijack"}),
        ("GET", f"/api/v1/organizations/{ids['org_b']}/members", None),
        (
            "POST",
            f"/api/v1/organizations/{ids['org_b']}/members",
            {"user_id": str(ids["outsider"]), "role": "MEMBER"},
        ),
        (
            "PATCH",
            f"/api/v1/organizations/{ids['org_b']}/members/{ids['bob_member']}",
            {"role": "ADMIN"},
        ),
        ("DELETE", f"/api/v1/organizations/{ids['org_b']}/members/{ids['bob_member']}", None),
    ):
        resp = client.request(method, path, json=payload, headers=_auth_headers(ids["alice_owner"]))
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"

    # Org A OWNER targeting an Org B member via Org A's membership routes gets 404.
    assert (
        client.patch(
            f"/api/v1/organizations/{ids['org_a']}/members/{ids['bob_member']}",
            json={"role": "ADMIN"},
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/organizations/{ids['org_a']}/members/{ids['bob_member']}",
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 404
    )

    # Actor/creator spoofing in body (extra="forbid" -> 422) or query params (ignored -> 403).
    assert (
        client.post(
            "/api/v1/organizations",
            json={"name": "Spoofed", "slug": "spoofed-org", "created_by": str(ids["bob_owner"])},
            headers=_auth_headers(ids["outsider"]),
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/organizations/{ids['org_a']}/members",
            json={
                "user_id": str(ids["outsider"]),
                "role": "MEMBER",
                "actor_user_id": str(ids["alice_owner"]),
            },
            headers=_auth_headers(ids["alice_member"]),
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/organizations/{ids['org_b']}?user_id={ids['bob_owner']}",
            json={"name": "Query Spoof"},
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 403
    )


def test_project_cross_tenant_isolation_roles_and_missing_resources(
    isolation_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """Projects enforce strict tenant boundaries, role separation, and 403/404 semantics."""
    client, session_factory, _ = isolation_env
    ids = _seed_multi_tenant_fixture(session_factory)

    # Cross-org project list returns only caller's org projects; foreign org list -> 403.
    list_a = client.get(
        f"/api/v1/organizations/{ids['org_a']}/projects",
        headers=_auth_headers(ids["alice_member"]),
    )
    assert list_a.status_code == 200
    assert [p["id"] for p in list_a.json()] == [str(ids["proj_a"])]

    assert (
        client.get(
            f"/api/v1/organizations/{ids['org_b']}/projects",
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 403
    )

    # Org A OWNER/ADMIN/MEMBER cannot read, update, or delete Org B's project via Org A -> 404.
    for caller in ("alice_owner", "alice_admin", "alice_member"):
        get_foreign = client.get(
            f"/api/v1/organizations/{ids['org_a']}/projects/{ids['proj_b']}",
            headers=_auth_headers(ids[caller]),
        )
        assert get_foreign.status_code == 404
        assert get_foreign.json()["error"]["code"] == "not_found"

    for caller in ("alice_owner", "alice_admin"):
        assert (
            client.patch(
                f"/api/v1/organizations/{ids['org_a']}/projects/{ids['proj_b']}",
                json={"name": "Cross Tenant Edit"},
                headers=_auth_headers(ids[caller]),
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/api/v1/organizations/{ids['org_a']}/projects/{ids['proj_b']}",
                headers=_auth_headers(ids[caller]),
            ).status_code
            == 404
        )

    # Missing org -> 404; missing project in own org -> 404; payload org override -> 422.
    assert (
        client.get(
            f"/api/v1/organizations/{uuid.uuid4()}/projects/{ids['proj_a']}",
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/organizations/{ids['org_a']}/projects/{uuid.uuid4()}",
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/organizations/{ids['org_a']}/projects",
            json={"name": "Spoofed Org", "organization_id": str(ids["org_b"])},
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 422
    )

    # MEMBER cannot write projects (403); OWNER and ADMIN retain create/update/delete.
    for method, path, payload in (
        ("POST", f"/api/v1/organizations/{ids['org_a']}/projects", {"name": "Blocked"}),
        ("PATCH", f"/api/v1/organizations/{ids['org_a']}/projects/{ids['proj_a']}", {"name": "X"}),
        ("DELETE", f"/api/v1/organizations/{ids['org_a']}/projects/{ids['proj_a']}", None),
    ):
        resp = client.request(
            method, path, json=payload, headers=_auth_headers(ids["alice_member"])
        )
        assert resp.status_code == 403

    created = client.post(
        f"/api/v1/organizations/{ids['org_a']}/projects",
        json={"name": "Admin Created"},
        headers=_auth_headers(ids["alice_admin"]),
    )
    assert created.status_code == 201
    created_id = created.json()["id"]

    updated = client.patch(
        f"/api/v1/organizations/{ids['org_a']}/projects/{created_id}",
        json={"name": "Owner Updated"},
        headers=_auth_headers(ids["alice_owner"]),
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Owner Updated"

    deleted = client.delete(
        f"/api/v1/organizations/{ids['org_a']}/projects/{created_id}",
        headers=_auth_headers(ids["alice_admin"]),
    )
    assert deleted.status_code == 204


async def test_inactive_removed_membership_revoked_and_redis_fail_closed(
    isolation_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """Inactive users, removed memberships, revoked JWTs, and Redis outages are all rejected."""
    client, session_factory, fake_redis = isolation_env
    ids = _seed_multi_tenant_fixture(session_factory)

    # Inactive ADMIN cannot access organization or project routes (401) or service layer (403).
    for method, path, payload in (
        ("GET", f"/api/v1/organizations/{ids['org_a']}", None),
        ("GET", f"/api/v1/organizations/{ids['org_a']}/members", None),
        ("GET", f"/api/v1/organizations/{ids['org_a']}/projects", None),
        ("POST", f"/api/v1/organizations/{ids['org_a']}/projects", {"name": "Blocked"}),
    ):
        resp = client.request(
            method, path, json=payload, headers=_auth_headers(ids["inactive_admin"])
        )
        assert resp.status_code == 401

    with session_factory() as db:
        for fn in (
            lambda: list_projects(db, ids["org_a"], actor_user_id=ids["inactive_admin"]),
            lambda: get_project(
                db, ids["org_a"], ids["proj_a"], actor_user_id=ids["inactive_admin"]
            ),
            lambda: create_project(
                db,
                ids["org_a"],
                ProjectCreate(name="Blocked"),
                actor_user_id=ids["inactive_admin"],
            ),
        ):
            with pytest.raises(ForbiddenError):
                fn()

    # Removing a MEMBER immediately revokes tenant access even with an unexpired token.
    member_headers = _auth_headers(ids["alice_member"])
    assert (
        client.get(
            f"/api/v1/organizations/{ids['org_a']}/projects",
            headers=member_headers,
        ).status_code
        == 200
    )
    del_resp = client.delete(
        f"/api/v1/organizations/{ids['org_a']}/members/{ids['alice_member']}",
        headers=_auth_headers(ids["alice_admin"]),
    )
    assert del_resp.status_code == 204
    assert (
        client.get(
            f"/api/v1/organizations/{ids['org_a']}/projects",
            headers=member_headers,
        ).status_code
        == 403
    )

    # Unauthenticated -> 401; revoked token -> 401; Redis outage -> 503 across org & project APIs.
    assert client.get(f"/api/v1/organizations/{ids['org_a']}").status_code == 401
    assert client.get(f"/api/v1/organizations/{ids['org_a']}/projects").status_code == 401

    owner_token = create_access_token(ids["alice_owner"])
    claims = verify_access_token(owner_token)
    await revoke_token(
        fake_redis,
        jti=claims["jti"],
        token_type=TokenType.ACCESS,
        exp=claims["exp"],
    )
    assert (
        client.get(
            f"/api/v1/organizations/{ids['org_a']}/projects",
            headers={"Authorization": f"Bearer {owner_token}"},
        ).status_code
        == 401
    )

    fake_redis.fail_on_ops = True
    assert (
        client.get(
            f"/api/v1/organizations/{ids['org_a']}",
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 503
    )
    assert (
        client.get(
            f"/api/v1/organizations/{ids['org_a']}/projects",
            headers=_auth_headers(ids["alice_owner"]),
        ).status_code
        == 503
    )


def test_database_cascade_delete_restrict_and_postgres_for_update_compilation(
    isolation_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """Verify FK CASCADE/RESTRICT on SQLite and PostgreSQL FOR UPDATE SQL compilation."""
    _, session_factory, _ = isolation_env
    ids = _seed_multi_tenant_fixture(session_factory)

    compiled_pg_selects: list[str] = []

    with session_factory() as db:

        @event.listens_for(db, "do_orm_execute")
        def _capture_pg_sql(orm_execute_state: ORMExecuteState) -> None:
            if orm_execute_state.is_select:
                sql = str(
                    orm_execute_state.statement.compile(dialect=postgresql.dialect())
                )
                compiled_pg_selects.append(sql)

        # Verify mutation services emit PostgreSQL FOR UPDATE in parent-first lock order.
        update_project(
            db,
            ids["org_a"],
            ids["proj_a"],
            ProjectUpdate(name="Locked Update"),
            actor_user_id=ids["alice_owner"],
        )
        assert len(compiled_pg_selects) >= 3
        assert "FROM organizations" in compiled_pg_selects[0]
        assert compiled_pg_selects[0].endswith("FOR UPDATE")
        assert "FROM organization_memberships" in compiled_pg_selects[1]
        assert compiled_pg_selects[1].endswith("FOR UPDATE")
        assert "FROM projects" in compiled_pg_selects[2]
        assert compiled_pg_selects[2].endswith("FOR UPDATE")

        compiled_pg_selects.clear()
        update_membership_role(
            db,
            ids["org_a"],
            ids["alice_member"],
            MembershipRoleUpdate(role=OrganizationRole.ADMIN),
            actor_user_id=ids["alice_owner"],
        )
        assert "FROM organizations" in compiled_pg_selects[0]
        assert compiled_pg_selects[0].endswith("FOR UPDATE")
        assert "FROM organization_memberships" in compiled_pg_selects[1]
        assert compiled_pg_selects[1].endswith("FOR UPDATE")

        compiled_pg_selects.clear()
        delete_project(db, ids["org_a"], ids["proj_a"], actor_user_id=ids["alice_owner"])
        assert "FROM organizations" in compiled_pg_selects[0]
        assert compiled_pg_selects[0].endswith("FOR UPDATE")
        assert "FROM projects" in compiled_pg_selects[2]
        assert compiled_pg_selects[2].endswith("FOR UPDATE")

        compiled_pg_selects.clear()
        remove_membership(db, ids["org_a"], ids["alice_member"], actor_user_id=ids["alice_owner"])
        assert "FROM organizations" in compiled_pg_selects[0]
        assert compiled_pg_selects[0].endswith("FOR UPDATE")

        event.remove(db, "do_orm_execute", _capture_pg_sql)

        # Recreate a project in Org A, then verify deleting Org A cascades to memberships/projects
        # while Org B rows remain untouched.
        extra_proj_a = create_project(
            db,
            ids["org_a"],
            ProjectCreate(name="Cascade Target"),
            actor_user_id=ids["alice_owner"],
        ).id

        # ON DELETE RESTRICT blocks deleting User who owns Organization.created_by.
        with pytest.raises(IntegrityError):
            db.execute(delete(User).where(User.id == ids["alice_owner"]))
            db.commit()
        db.rollback()

        db.execute(delete(Organization).where(Organization.id == ids["org_a"]))
        db.commit()

        assert db.scalar(select(Organization).where(Organization.id == ids["org_a"])) is None
        assert db.scalar(select(Project).where(Project.id == extra_proj_a)) is None
        assert (
            list(
                db.scalars(
                    select(OrganizationMembership).where(
                        OrganizationMembership.organization_id == ids["org_a"]
                    )
                ).all()
            )
            == []
        )

        # Org B organization, memberships, and project remain completely intact.
        assert db.scalar(select(Organization).where(Organization.id == ids["org_b"])) is not None
        assert db.scalar(select(Project).where(Project.id == ids["proj_b"])) is not None
        assert (
            len(
                list(
                    db.scalars(
                        select(OrganizationMembership).where(
                            OrganizationMembership.organization_id == ids["org_b"]
                        )
                    ).all()
                )
            )
            == 2
        )
