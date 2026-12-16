"""Isolated API tests for /api/v1/organizations/{organization_id}/projects endpoints."""

import uuid
from collections.abc import AsyncGenerator, Generator

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.jwt import TokenType
from app.core.security import create_access_token, hash_password, verify_access_token
from app.db.base import Base, User
from app.db.redis import get_redis
from app.db.session import get_db
from app.main import app
from app.modules.auth.revocation import revoke_token
from app.modules.organizations.models import OrganizationRole
from app.modules.organizations.schemas import MembershipCreate, OrganizationCreate
from app.modules.organizations.service import add_membership, create_organization
from app.modules.projects.schemas import ProjectCreate
from app.modules.projects.service import create_project

TEST_JWT_SECRET = "isolated-project-api-signing-key-32b"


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
def project_client(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[TestClient, sessionmaker[Session], FakeAsyncRedis], None, None]:
    """Provide a TestClient against app.main backed by SQLite (FKs on) and FakeAsyncRedis."""
    monkeypatch.setattr(settings, "APP_SECRET_KEY", TEST_JWT_SECRET)

    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(sqlite_engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=sqlite_engine)
    Base.metadata.create_all(bind=sqlite_engine)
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
        Base.metadata.drop_all(bind=sqlite_engine)
        sqlite_engine.dispose()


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


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    token = create_access_token(user_id)
    return {"Authorization": f"Bearer {token}"}


def test_project_routes_registered_without_duplicate_prefixes() -> None:
    """Verify exact /api/v1/organizations/{organization_id}/projects routes on app."""
    paths = app.openapi()["paths"]
    project_paths = {
        path: set(methods.keys())
        for path, methods in paths.items()
        if "/projects" in path
    }

    collection_path = "/api/v1/organizations/{organization_id}/projects"
    item_path = "/api/v1/organizations/{organization_id}/projects/{project_id}"
    assert set(project_paths.keys()) == {collection_path, item_path}
    assert project_paths[collection_path] == {"get", "post"}
    assert project_paths[item_path] == {"get", "patch", "delete"}


async def test_unauthenticated_revoked_inactive_and_redis_outage_rejected(
    project_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """All five project endpoints enforce JWT, revocation, active-user, and Redis checks."""
    client, session_factory, fake_redis = project_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="proj-auth-owner@example.com")
        inactive_id = _seed_user(db, email="proj-auth-inactive@example.com", is_active=False)
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Auth Org", slug="proj-auth-org"),
        ).id
        project_id = create_project(
            db,
            org_id,
            ProjectCreate(name="Auth Project"),
            actor_user_id=owner_id,
        ).id

    endpoints = [
        ("POST", f"/api/v1/organizations/{org_id}/projects", {"name": "New"}),
        ("GET", f"/api/v1/organizations/{org_id}/projects", None),
        ("GET", f"/api/v1/organizations/{org_id}/projects/{project_id}", None),
        ("PATCH", f"/api/v1/organizations/{org_id}/projects/{project_id}", {"name": "Upd"}),
        ("DELETE", f"/api/v1/organizations/{org_id}/projects/{project_id}", None),
    ]

    for method, path, payload in endpoints:
        unauth = client.request(method, path, json=payload)
        assert unauth.status_code == 401
        assert unauth.json()["error"]["code"] == "unauthorized"

        inactive_resp = client.request(
            method,
            path,
            json=payload,
            headers=_auth_headers(inactive_id),
        )
        assert inactive_resp.status_code == 401
        assert inactive_resp.json()["error"]["code"] == "unauthorized"

    token = create_access_token(owner_id)
    claims = verify_access_token(token)
    await revoke_token(
        fake_redis,
        jti=claims["jti"],
        token_type=TokenType.ACCESS,
        exp=claims["exp"],
    )
    for method, path, payload in endpoints:
        revoked_resp = client.request(
            method,
            path,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert revoked_resp.status_code == 401
        assert revoked_resp.json()["error"]["code"] == "unauthorized"

    fake_redis.fail_on_ops = True
    for method, path, payload in endpoints:
        outage_resp = client.request(
            method,
            path,
            json=payload,
            headers=_auth_headers(owner_id),
        )
        assert outage_resp.status_code == 503
        assert outage_resp.json()["error"]["code"] == "service_unavailable"


def test_owner_and_admin_project_crud_and_partial_updates(
    project_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """OWNER and ADMIN can create, list, retrieve, partially update, and delete projects."""
    client, session_factory, _ = project_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="crud-owner@example.com")
        admin_id = _seed_user(db, email="crud-admin@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="CRUD Org", slug="crud-org"),
        ).id
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=admin_id, role=OrganizationRole.ADMIN),
            actor_user_id=owner_id,
        )

    # OWNER creates project -> 201.
    create_resp = client.post(
        f"/api/v1/organizations/{org_id}/projects",
        json={"name": "  Core Scanner  ", "description": "  SAST pipeline  "},
        headers=_auth_headers(owner_id),
    )
    assert create_resp.status_code == 201
    p1 = create_resp.json()
    assert p1["organization_id"] == str(org_id)
    assert p1["name"] == "Core Scanner"
    assert p1["description"] == "SAST pipeline"
    assert "id" in p1
    assert "created_at" in p1

    # ADMIN creates project with omitted description -> 201.
    admin_create = client.post(
        f"/api/v1/organizations/{org_id}/projects",
        json={"name": "Remediation Engine"},
        headers=_auth_headers(admin_id),
    )
    assert admin_create.status_code == 201
    p2 = admin_create.json()
    assert p2["description"] is None

    # List -> 200.
    list_resp = client.get(
        f"/api/v1/organizations/{org_id}/projects",
        headers=_auth_headers(admin_id),
    )
    assert list_resp.status_code == 200
    assert {item["id"] for item in list_resp.json()} == {p1["id"], p2["id"]}

    # Retrieve -> 200.
    get_resp = client.get(
        f"/api/v1/organizations/{org_id}/projects/{p1['id']}",
        headers=_auth_headers(owner_id),
    )
    assert get_resp.status_code == 200
    assert get_resp.json() == p1

    # ADMIN partial update (name only) preserves description.
    patch_name = client.patch(
        f"/api/v1/organizations/{org_id}/projects/{p1['id']}",
        json={"name": "  Scanner v2  "},
        headers=_auth_headers(admin_id),
    )
    assert patch_name.status_code == 200
    assert patch_name.json()["name"] == "Scanner v2"
    assert patch_name.json()["description"] == "SAST pipeline"

    # OWNER explicit description=null clears description while preserving name.
    clear_desc = client.patch(
        f"/api/v1/organizations/{org_id}/projects/{p1['id']}",
        json={"description": None},
        headers=_auth_headers(owner_id),
    )
    assert clear_desc.status_code == 200
    assert clear_desc.json()["name"] == "Scanner v2"
    assert clear_desc.json()["description"] is None

    # ADMIN and OWNER delete -> 204 with empty body.
    del_p2 = client.delete(
        f"/api/v1/organizations/{org_id}/projects/{p2['id']}",
        headers=_auth_headers(admin_id),
    )
    assert del_p2.status_code == 204
    assert del_p2.content == b""

    del_p1 = client.delete(
        f"/api/v1/organizations/{org_id}/projects/{p1['id']}",
        headers=_auth_headers(owner_id),
    )
    assert del_p1.status_code == 204
    assert del_p1.content == b""

    assert (
        client.get(
            f"/api/v1/organizations/{org_id}/projects",
            headers=_auth_headers(owner_id),
        ).json()
        == []
    )


def test_member_read_only_and_nonmember_rejected(
    project_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """MEMBER can list/retrieve projects but gets 403 on writes; nonmember gets 403 on all."""
    client, session_factory, _ = project_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="perm-owner@example.com")
        member_id = _seed_user(db, email="perm-member@example.com")
        outsider_id = _seed_user(db, email="perm-outsider@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Perm Org", slug="perm-proj-org"),
        ).id
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=member_id, role=OrganizationRole.MEMBER),
            actor_user_id=owner_id,
        )
        project_id = create_project(
            db,
            org_id,
            ProjectCreate(name="Member Visible"),
            actor_user_id=owner_id,
        ).id

    # MEMBER reads -> 200.
    member_list = client.get(
        f"/api/v1/organizations/{org_id}/projects",
        headers=_auth_headers(member_id),
    )
    assert member_list.status_code == 200
    assert [item["id"] for item in member_list.json()] == [str(project_id)]

    member_get = client.get(
        f"/api/v1/organizations/{org_id}/projects/{project_id}",
        headers=_auth_headers(member_id),
    )
    assert member_get.status_code == 200
    assert member_get.json()["name"] == "Member Visible"

    # MEMBER writes -> 403.
    for method, path, payload in (
        ("POST", f"/api/v1/organizations/{org_id}/projects", {"name": "Blocked"}),
        ("PATCH", f"/api/v1/organizations/{org_id}/projects/{project_id}", {"name": "Blocked"}),
        ("DELETE", f"/api/v1/organizations/{org_id}/projects/{project_id}", None),
    ):
        resp = client.request(method, path, json=payload, headers=_auth_headers(member_id))
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"

    # Nonmember -> 403 on all routes.
    for method, path, payload in (
        ("POST", f"/api/v1/organizations/{org_id}/projects", {"name": "Blocked"}),
        ("GET", f"/api/v1/organizations/{org_id}/projects", None),
        ("GET", f"/api/v1/organizations/{org_id}/projects/{project_id}", None),
        ("PATCH", f"/api/v1/organizations/{org_id}/projects/{project_id}", {"name": "Blocked"}),
        ("DELETE", f"/api/v1/organizations/{org_id}/projects/{project_id}", None),
    ):
        resp = client.request(method, path, json=payload, headers=_auth_headers(outsider_id))
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"


def test_cross_organization_isolation_and_not_found_cases(
    project_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """Foreign organization/project IDs return 403/404 without leaking cross-tenant projects."""
    client, session_factory, _ = project_client
    with session_factory() as db:
        alice_id = _seed_user(db, email="iso-alice@example.com")
        bob_id = _seed_user(db, email="iso-bob@example.com")
        org_a_id = create_organization(
            db,
            alice_id,
            OrganizationCreate(name="Org Alpha", slug="iso-org-alpha"),
        ).id
        org_b_id = create_organization(
            db,
            bob_id,
            OrganizationCreate(name="Org Beta", slug="iso-org-beta"),
        ).id
        project_b_id = create_project(
            db,
            org_b_id,
            ProjectCreate(name="Beta Secret", description="Private"),
            actor_user_id=bob_id,
        ).id

    # Alice accessing Org B directly -> 403.
    for method, path, payload in (
        ("POST", f"/api/v1/organizations/{org_b_id}/projects", {"name": "X"}),
        ("GET", f"/api/v1/organizations/{org_b_id}/projects", None),
        ("GET", f"/api/v1/organizations/{org_b_id}/projects/{project_b_id}", None),
        ("PATCH", f"/api/v1/organizations/{org_b_id}/projects/{project_b_id}", {"name": "X"}),
        ("DELETE", f"/api/v1/organizations/{org_b_id}/projects/{project_b_id}", None),
    ):
        resp = client.request(method, path, json=payload, headers=_auth_headers(alice_id))
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"

    # Alice using her own Org A with Org B's project_id -> 404 (no leak or mutation).
    for method, path, payload in (
        ("GET", f"/api/v1/organizations/{org_a_id}/projects/{project_b_id}", None),
        ("PATCH", f"/api/v1/organizations/{org_a_id}/projects/{project_b_id}", {"name": "Hacked"}),
        ("DELETE", f"/api/v1/organizations/{org_a_id}/projects/{project_b_id}", None),
    ):
        resp = client.request(method, path, json=payload, headers=_auth_headers(alice_id))
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "not_found"

    # Nonexistent organization -> 404.
    missing_org_id = uuid.uuid4()
    for method, path, payload in (
        ("POST", f"/api/v1/organizations/{missing_org_id}/projects", {"name": "Missing"}),
        ("GET", f"/api/v1/organizations/{missing_org_id}/projects", None),
        ("GET", f"/api/v1/organizations/{missing_org_id}/projects/{project_b_id}", None),
        ("PATCH", f"/api/v1/organizations/{missing_org_id}/projects/{project_b_id}", {"name": "X"}),
        ("DELETE", f"/api/v1/organizations/{missing_org_id}/projects/{project_b_id}", None),
    ):
        resp = client.request(method, path, json=payload, headers=_auth_headers(alice_id))
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "not_found"

    # Confirm Bob's Org B project remains unchanged.
    bob_get = client.get(
        f"/api/v1/organizations/{org_b_id}/projects/{project_b_id}",
        headers=_auth_headers(bob_id),
    )
    assert bob_get.status_code == 200
    assert bob_get.json()["name"] == "Beta Secret"
    assert bob_get.json()["description"] == "Private"


def test_invalid_project_payloads_and_uuids_return_422(
    project_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """Invalid payloads, extra ownership/system fields, empty PATCH, and null name return 422."""
    client, session_factory, _ = project_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="val-owner@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Val Org", slug="val-proj-org"),
        ).id
        project_id = create_project(
            db,
            org_id,
            ProjectCreate(name="Valid Project"),
            actor_user_id=owner_id,
        ).id

    # Invalid create payloads -> 422.
    for bad_create in (
        {"name": "   "},
        {"name": "x" * 256},
        {"name": "Valid", "organization_id": str(uuid.uuid4())},
        {"name": "Valid", "id": str(uuid.uuid4())},
        {"name": "Valid", "actor_user_id": str(uuid.uuid4())},
    ):
        resp = client.post(
            f"/api/v1/organizations/{org_id}/projects",
            json=bad_create,
            headers=_auth_headers(owner_id),
        )
        assert resp.status_code == 422

    # Invalid update payloads (empty {}, name=null, blank, oversized, extra fields) -> 422.
    for bad_update in (
        {},
        {"name": None},
        {"name": "   "},
        {"name": "x" * 256},
        {"name": "Valid", "organization_id": str(uuid.uuid4())},
    ):
        resp = client.patch(
            f"/api/v1/organizations/{org_id}/projects/{project_id}",
            json=bad_update,
            headers=_auth_headers(owner_id),
        )
        assert resp.status_code == 422

    # Invalid UUID path parameters -> 422.
    assert (
        client.get(
            "/api/v1/organizations/not-a-uuid/projects",
            headers=_auth_headers(owner_id),
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/organizations/{org_id}/projects/not-a-uuid",
            headers=_auth_headers(owner_id),
        ).status_code
        == 422
    )
