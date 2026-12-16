"""Focused tests for organization membership and role authorization dependencies."""

import uuid
from collections.abc import AsyncGenerator, Generator
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from redis.exceptions import RedisError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.jwt import TokenType
from app.core.security import create_access_token, hash_password, verify_access_token
from app.db.base import Base, OrganizationMembership, User
from app.db.redis import get_redis
from app.db.session import get_db
from app.modules.auth.revocation import revoke_token
from app.modules.organizations.dependencies import (
    get_current_organization_membership,
    require_organization_roles,
)
from app.modules.organizations.models import OrganizationRole
from app.modules.organizations.schemas import MembershipCreate, OrganizationCreate
from app.modules.organizations.service import add_membership, create_organization

TEST_JWT_SECRET = "isolated-org-deps-signing-key-32bytes"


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


def _build_test_app() -> FastAPI:
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/orgs/{organization_id}/membership")
    def read_membership(
        membership: Annotated[
            OrganizationMembership,
            Depends(get_current_organization_membership),
        ],
    ) -> dict[str, str]:
        return {
            "organization_id": str(membership.organization_id),
            "user_id": str(membership.user_id),
            "role": membership.role.value,
        }

    @test_app.get("/orgs/{organization_id}/view")
    def view_org(
        membership: Annotated[
            OrganizationMembership,
            Depends(
                require_organization_roles(
                    OrganizationRole.OWNER,
                    OrganizationRole.ADMIN,
                    OrganizationRole.MEMBER,
                )
            ),
        ],
    ) -> dict[str, str]:
        return {"role": membership.role.value}

    @test_app.patch("/orgs/{organization_id}/manage")
    def manage_org(
        membership: Annotated[
            OrganizationMembership,
            Depends(require_organization_roles(OrganizationRole.OWNER, OrganizationRole.ADMIN)),
        ],
    ) -> dict[str, str]:
        return {"role": membership.role.value}

    @test_app.delete("/orgs/{organization_id}/owner-only")
    def owner_only(
        membership: Annotated[
            OrganizationMembership,
            Depends(require_organization_roles(OrganizationRole.OWNER)),
        ],
    ) -> dict[str, str]:
        return {"role": membership.role.value}

    return test_app


@pytest.fixture
def org_deps_env(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[
    tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
    None,
    None,
]:
    """Provide an isolated FastAPI TestClient, SQLite DB, FakeAsyncRedis, and SQL query log."""
    monkeypatch.setattr(settings, "APP_SECRET_KEY", TEST_JWT_SECRET)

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
    fake_redis = FakeAsyncRedis()
    test_app = _build_test_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    async def override_get_redis() -> AsyncGenerator[FakeAsyncRedis, None]:
        yield fake_redis

    test_app.dependency_overrides[get_db] = override_get_db
    test_app.dependency_overrides[get_redis] = override_get_redis

    try:
        with TestClient(test_app) as client:
            yield client, TestingSessionLocal, fake_redis, executed_sql, test_app
    finally:
        test_app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _seed_user(db: Session, *, email: str, is_active: bool = True) -> uuid.UUID:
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
    return user.id


def _auth_header(user_id: uuid.UUID) -> dict[str, str]:
    token = create_access_token(user_id)
    return {"Authorization": f"Bearer {token}"}


def test_membership_lookup_returns_owner_admin_and_member(
    org_deps_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
) -> None:
    """get_current_organization_membership returns OWNER, ADMIN, and MEMBER memberships."""
    client, session_factory, _, _, _ = org_deps_env
    with session_factory() as db:
        owner_id = _seed_user(db, email="owner@example.com")
        admin_id = _seed_user(db, email="admin@example.com")
        member_id = _seed_user(db, email="member@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Lookup Org", slug="lookup-org"),
        ).id
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=admin_id, role=OrganizationRole.ADMIN),
            actor_user_id=owner_id,
        )
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=member_id, role=OrganizationRole.MEMBER),
            actor_user_id=owner_id,
        )

    for user_id, expected_role in (
        (owner_id, "OWNER"),
        (admin_id, "ADMIN"),
        (member_id, "MEMBER"),
    ):
        response = client.get(
            f"/orgs/{org_id}/membership",
            headers=_auth_header(user_id),
        )
        assert response.status_code == 200
        assert response.json() == {
            "organization_id": str(org_id),
            "user_id": str(user_id),
            "role": expected_role,
        }


def test_non_member_returns_403_and_nonexistent_org_returns_404(
    org_deps_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
) -> None:
    """Existing org without membership returns 403; nonexistent org returns 404."""
    client, session_factory, _, _, _ = org_deps_env
    with session_factory() as db:
        owner_id = _seed_user(db, email="org-owner@example.com")
        outsider_id = _seed_user(db, email="outsider@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Private Org", slug="private-org"),
        ).id

    forbidden_resp = client.get(
        f"/orgs/{org_id}/membership",
        headers=_auth_header(outsider_id),
    )
    assert forbidden_resp.status_code == 403
    assert forbidden_resp.json()["error"]["code"] == "forbidden"

    not_found_resp = client.get(
        f"/orgs/{uuid.uuid4()}/membership",
        headers=_auth_header(owner_id),
    )
    assert not_found_resp.status_code == 404
    assert not_found_resp.json()["error"]["code"] == "not_found"


def test_cross_tenant_isolation_and_ignores_client_supplied_user_id(
    org_deps_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
) -> None:
    """Membership in Org A grants no access to Org B even if client passes Org B user_id."""
    client, session_factory, _, _, _ = org_deps_env
    with session_factory() as db:
        alice_id = _seed_user(db, email="alice-tenant@example.com")
        bob_id = _seed_user(db, email="bob-tenant@example.com")
        org_a_id = create_organization(
            db,
            alice_id,
            OrganizationCreate(name="Org Alpha", slug="org-alpha"),
        ).id
        org_b_id = create_organization(
            db,
            bob_id,
            OrganizationCreate(name="Org Beta", slug="org-beta"),
        ).id

    # Alice has OWNER in Org A, so Org A succeeds.
    ok_resp = client.get(
        f"/orgs/{org_a_id}/membership",
        headers=_auth_header(alice_id),
    )
    assert ok_resp.status_code == 200

    # Alice cannot access Org B, even when passing Bob's user_id via query param.
    cross_tenant_resp = client.get(
        f"/orgs/{org_b_id}/membership?user_id={bob_id}",
        headers=_auth_header(alice_id),
    )
    assert cross_tenant_resp.status_code == 403
    assert cross_tenant_resp.json()["error"]["code"] == "forbidden"


def test_require_organization_roles_enforces_policies(
    org_deps_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
) -> None:
    """require_organization_roles allows matching roles and rejects others with 403."""
    client, session_factory, _, _, _ = org_deps_env
    with session_factory() as db:
        owner_id = _seed_user(db, email="policy-owner@example.com")
        admin_id = _seed_user(db, email="policy-admin@example.com")
        member_id = _seed_user(db, email="policy-member@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Policy Org", slug="policy-org"),
        ).id
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=admin_id, role=OrganizationRole.ADMIN),
            actor_user_id=owner_id,
        )
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=member_id, role=OrganizationRole.MEMBER),
            actor_user_id=owner_id,
        )

    # View: OWNER, ADMIN, MEMBER -> all 200
    for user_id in (owner_id, admin_id, member_id):
        assert (
            client.get(f"/orgs/{org_id}/view", headers=_auth_header(user_id)).status_code == 200
        )

    # Manage: OWNER, ADMIN -> 200; MEMBER -> 403
    assert (
        client.patch(f"/orgs/{org_id}/manage", headers=_auth_header(owner_id)).status_code == 200
    )
    assert (
        client.patch(f"/orgs/{org_id}/manage", headers=_auth_header(admin_id)).status_code == 200
    )
    member_manage = client.patch(f"/orgs/{org_id}/manage", headers=_auth_header(member_id))
    assert member_manage.status_code == 403
    assert member_manage.json()["error"]["code"] == "forbidden"

    # Owner-only: OWNER -> 200; ADMIN & MEMBER -> 403
    assert (
        client.delete(
            f"/orgs/{org_id}/owner-only", headers=_auth_header(owner_id)
        ).status_code
        == 200
    )
    assert (
        client.delete(
            f"/orgs/{org_id}/owner-only", headers=_auth_header(admin_id)
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/orgs/{org_id}/owner-only", headers=_auth_header(member_id)
        ).status_code
        == 403
    )


async def test_unauthenticated_revoked_and_redis_outage_fail_before_authorization(
    org_deps_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
) -> None:
    """Authentication runs before org lookup and preserves JWT/Redis revocation behavior."""
    client, session_factory, fake_redis, executed_sql, _ = org_deps_env
    with session_factory() as db:
        owner_id = _seed_user(db, email="auth-first@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Auth First Org", slug="auth-first-org"),
        ).id

    executed_sql.clear()
    missing_auth = client.get(f"/orgs/{uuid.uuid4()}/membership")
    assert missing_auth.status_code == 401
    assert executed_sql == []

    invalid_token = client.get(
        f"/orgs/{org_id}/membership",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert invalid_token.status_code == 401
    assert executed_sql == []

    # Revoked token is rejected with 401 without querying organizations.
    token = create_access_token(owner_id)
    claims = verify_access_token(token)
    await revoke_token(
        fake_redis,
        jti=claims["jti"],
        token_type=TokenType.ACCESS,
        exp=claims["exp"],
    )
    executed_sql.clear()
    revoked_resp = client.get(
        f"/orgs/{org_id}/membership",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert revoked_resp.status_code == 401
    assert executed_sql == []

    # Redis unavailability fails closed with 503 before touching org tables.
    fake_redis.fail_on_ops = True
    outage_resp = client.get(
        f"/orgs/{org_id}/membership",
        headers=_auth_header(owner_id),
    )
    assert outage_resp.status_code == 503
    assert executed_sql == []


def test_invalid_organization_uuid_returns_422(
    org_deps_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
) -> None:
    """Malformed organization_id path values trigger FastAPI 422 validation error."""
    client, session_factory, _, _, _ = org_deps_env
    with session_factory() as db:
        owner_id = _seed_user(db, email="uuid-check@example.com")

    response = client.get(
        "/orgs/not-a-valid-uuid/membership",
        headers=_auth_header(owner_id),
    )
    assert response.status_code == 422


def test_require_organization_roles_reuses_membership_dependency_without_duplicate_query(
    org_deps_env: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis, list[str], FastAPI],
) -> None:
    """require_organization_roles issues only one membership query and honors overrides."""
    client, session_factory, _, executed_sql, test_app = org_deps_env
    with session_factory() as db:
        owner_id = _seed_user(db, email="single-query@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Single Query Org", slug="single-query-org"),
        ).id

    executed_sql.clear()
    response = client.patch(
        f"/orgs/{org_id}/manage",
        headers=_auth_header(owner_id),
    )
    assert response.status_code == 200

    membership_queries = [
        stmt for stmt in executed_sql if "organization_memberships" in stmt
    ]
    assert len(membership_queries) == 1

    # Verify dependency_overrides on get_current_organization_membership flows into the factory.
    overridden_membership = OrganizationMembership(
        id=uuid.uuid4(),
        organization_id=org_id,
        user_id=owner_id,
        role=OrganizationRole.MEMBER,
    )
    test_app.dependency_overrides[get_current_organization_membership] = (
        lambda: overridden_membership
    )
    overridden_resp = client.patch(f"/orgs/{org_id}/manage")
    assert overridden_resp.status_code == 403


def test_require_organization_roles_rejects_invalid_role_configuration() -> None:
    """Factory raises ValueError for empty roles or non-OrganizationRole values."""
    with pytest.raises(ValueError, match="At least one OrganizationRole"):
        require_organization_roles()

    with pytest.raises(ValueError, match="OrganizationRole enum members"):
        require_organization_roles("OWNER")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="OrganizationRole enum members"):
        require_organization_roles(OrganizationRole.ADMIN, "SUPERADMIN")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="OrganizationRole enum members"):
        require_organization_roles(None)  # type: ignore[arg-type]
