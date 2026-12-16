"""Isolated API tests for /api/v1/organizations CRUD endpoints."""

import uuid
from collections.abc import AsyncGenerator, Generator

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.jwt import TokenType
from app.core.security import create_access_token, hash_password, verify_access_token
from app.db.base import Base, OrganizationMembership, User
from app.db.redis import get_redis
from app.db.session import get_db
from app.main import app
from app.modules.auth.revocation import revoke_token
from app.modules.organizations.models import OrganizationRole
from app.modules.organizations.schemas import MembershipCreate, OrganizationCreate
from app.modules.organizations.service import add_membership, create_organization

TEST_JWT_SECRET = "isolated-org-api-test-signing-key-32b"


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
def org_client(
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


def test_create_organization_returns_201_and_assigns_owner_membership(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """POST /api/v1/organizations creates org, derives created_by, and creates OWNER row."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        creator_id = _seed_user(db, email="creator@example.com")

    response = client.post(
        "/api/v1/organizations",
        json={"name": "  INDEX_0 Security  ", "slug": "  Index0-Sec  "},
        headers=_auth_headers(creator_id),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "INDEX_0 Security"
    assert body["slug"] == "index0-sec"
    assert body["created_by"] == str(creator_id)
    assert "id" in body
    assert "created_at" in body
    assert "updated_at" in body

    org_id = uuid.UUID(body["id"])
    with session_factory() as db:
        memberships = list(
            db.scalars(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == org_id
                )
            ).all()
        )
        assert len(memberships) == 1
        assert memberships[0].user_id == creator_id
        assert memberships[0].role == OrganizationRole.OWNER


def test_create_organization_rejects_duplicate_slug_and_identity_override(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """POST rejects duplicate slugs with 409 and extra created_by/invalid payloads with 422."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        alice_id = _seed_user(db, email="alice@example.com")
        bob_id = _seed_user(db, email="bob@example.com")

    first = client.post(
        "/api/v1/organizations",
        json={"name": "Alpha", "slug": "alpha-org"},
        headers=_auth_headers(alice_id),
    )
    assert first.status_code == 201

    duplicate = client.post(
        "/api/v1/organizations",
        json={"name": "Alpha Duplicate", "slug": "alpha-org"},
        headers=_auth_headers(bob_id),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"

    spoof_creator = client.post(
        "/api/v1/organizations",
        json={"name": "Spoof", "slug": "spoof-org", "created_by": str(alice_id)},
        headers=_auth_headers(bob_id),
    )
    assert spoof_creator.status_code == 422

    invalid_payload = client.post(
        "/api/v1/organizations",
        json={"name": "   ", "slug": "-bad--slug"},
        headers=_auth_headers(bob_id),
    )
    assert invalid_payload.status_code == 422


async def test_unauthenticated_and_revoked_requests_rejected_on_all_endpoints(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """All four organization endpoints require valid unrevoked authentication."""
    client, session_factory, fake_redis = org_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="auth-check@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Auth Check Org", slug="auth-check-org"),
        ).id

    endpoints = [
        ("POST", "/api/v1/organizations", {"name": "New", "slug": "new-org"}),
        ("GET", "/api/v1/organizations", None),
        ("GET", f"/api/v1/organizations/{org_id}", None),
        ("PATCH", f"/api/v1/organizations/{org_id}", {"name": "Updated"}),
    ]

    for method, path, payload in endpoints:
        resp = client.request(method, path, json=payload)
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "unauthorized"

    token = create_access_token(owner_id)
    claims = verify_access_token(token)
    await revoke_token(
        fake_redis,
        jti=claims["jti"],
        token_type=TokenType.ACCESS,
        exp=claims["exp"],
    )
    for method, path, payload in endpoints:
        resp = client.request(
            method,
            path,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "unauthorized"


def test_list_organizations_returns_only_authenticated_users_memberships(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """GET /api/v1/organizations returns only orgs where caller holds a membership."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        alice_id = _seed_user(db, email="list-alice@example.com")
        bob_id = _seed_user(db, email="list-bob@example.com")
        charlie_id = _seed_user(db, email="list-charlie@example.com")

        org_alice_id = create_organization(
            db,
            alice_id,
            OrganizationCreate(name="Alice Org", slug="alice-org"),
        ).id
        org_shared_id = create_organization(
            db,
            bob_id,
            OrganizationCreate(name="Shared Org", slug="shared-org"),
        ).id
        org_bob_id = create_organization(
            db,
            bob_id,
            OrganizationCreate(name="Bob Org", slug="bob-org"),
        ).id
        add_membership(
            db,
            org_shared_id,
            MembershipCreate(user_id=alice_id, role=OrganizationRole.MEMBER),
            actor_user_id=bob_id,
        )

    alice_resp = client.get("/api/v1/organizations", headers=_auth_headers(alice_id))
    assert alice_resp.status_code == 200
    alice_ids = {item["id"] for item in alice_resp.json()}
    assert alice_ids == {str(org_alice_id), str(org_shared_id)}
    assert str(org_bob_id) not in alice_ids

    charlie_resp = client.get("/api/v1/organizations", headers=_auth_headers(charlie_id))
    assert charlie_resp.status_code == 200
    assert charlie_resp.json() == []


def test_get_organization_allows_all_member_roles_and_rejects_outsiders_or_missing(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """GET /organizations/{id} allows OWNER/ADMIN/MEMBER and rejects nonmembers/missing orgs."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="get-owner@example.com")
        admin_id = _seed_user(db, email="get-admin@example.com")
        member_id = _seed_user(db, email="get-member@example.com")
        outsider_id = _seed_user(db, email="get-outsider@example.com")
        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Readable Org", slug="readable-org"),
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

    for user_id in (owner_id, admin_id, member_id):
        resp = client.get(f"/api/v1/organizations/{org_id}", headers=_auth_headers(user_id))
        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == str(org_id)
        assert body["name"] == "Readable Org"
        assert body["slug"] == "readable-org"

    outsider_resp = client.get(
        f"/api/v1/organizations/{org_id}",
        headers=_auth_headers(outsider_id),
    )
    assert outsider_resp.status_code == 403
    assert outsider_resp.json()["error"]["code"] == "forbidden"

    missing_resp = client.get(
        f"/api/v1/organizations/{uuid.uuid4()}",
        headers=_auth_headers(owner_id),
    )
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "not_found"

    invalid_uuid_resp = client.get(
        "/api/v1/organizations/not-a-uuid",
        headers=_auth_headers(owner_id),
    )
    assert invalid_uuid_resp.status_code == 422


def test_update_organization_permissions_partial_fields_and_error_cases(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """PATCH /organizations/{id} allows OWNER/ADMIN and rejects MEMBER/nonmembers/missing orgs."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="patch-owner@example.com")
        admin_id = _seed_user(db, email="patch-admin@example.com")
        member_id = _seed_user(db, email="patch-member@example.com")
        outsider_id = _seed_user(db, email="patch-outsider@example.com")

        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Original Org", slug="original-org"),
        ).id
        other_slug_org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Other Org", slug="taken-slug"),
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

    assert other_slug_org_id != org_id

    # OWNER partial update (name only) preserves slug.
    owner_patch = client.patch(
        f"/api/v1/organizations/{org_id}",
        json={"name": "  Owner Renamed  "},
        headers=_auth_headers(owner_id),
    )
    assert owner_patch.status_code == 200
    assert owner_patch.json()["name"] == "Owner Renamed"
    assert owner_patch.json()["slug"] == "original-org"

    # ADMIN partial update (slug only) preserves name.
    admin_patch = client.patch(
        f"/api/v1/organizations/{org_id}",
        json={"slug": "admin-updated-slug"},
        headers=_auth_headers(admin_id),
    )
    assert admin_patch.status_code == 200
    assert admin_patch.json()["name"] == "Owner Renamed"
    assert admin_patch.json()["slug"] == "admin-updated-slug"

    # Duplicate slug conflict -> 409.
    conflict_patch = client.patch(
        f"/api/v1/organizations/{org_id}",
        json={"slug": "taken-slug"},
        headers=_auth_headers(owner_id),
    )
    assert conflict_patch.status_code == 409
    assert conflict_patch.json()["error"]["code"] == "conflict"

    # Empty / unknown-field payloads -> 422.
    assert (
        client.patch(
            f"/api/v1/organizations/{org_id}",
            json={},
            headers=_auth_headers(owner_id),
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/organizations/{org_id}",
            json={"name": "Valid", "created_by": str(member_id)},
            headers=_auth_headers(owner_id),
        ).status_code
        == 422
    )

    # MEMBER and nonmember -> 403.
    member_patch = client.patch(
        f"/api/v1/organizations/{org_id}",
        json={"name": "Should Fail"},
        headers=_auth_headers(member_id),
    )
    assert member_patch.status_code == 403
    assert member_patch.json()["error"]["code"] == "forbidden"

    outsider_patch = client.patch(
        f"/api/v1/organizations/{org_id}",
        json={"name": "Should Fail"},
        headers=_auth_headers(outsider_id),
    )
    assert outsider_patch.status_code == 403
    assert outsider_patch.json()["error"]["code"] == "forbidden"

    # Nonexistent org -> 404.
    missing_patch = client.patch(
        f"/api/v1/organizations/{uuid.uuid4()}",
        json={"name": "Missing"},
        headers=_auth_headers(owner_id),
    )
    assert missing_patch.status_code == 404
    assert missing_patch.json()["error"]["code"] == "not_found"


def test_list_organization_members_permissions_and_scoping(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """GET /organizations/{id}/members allows OWNER/ADMIN/MEMBER and enforces scoping."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="mem-list-owner@example.com")
        admin_id = _seed_user(db, email="mem-list-admin@example.com")
        member_id = _seed_user(db, email="mem-list-member@example.com")
        outsider_id = _seed_user(db, email="mem-list-outsider@example.com")

        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Members Org", slug="members-org"),
        ).id
        other_org_id = create_organization(
            db,
            outsider_id,
            OrganizationCreate(name="Other Members Org", slug="other-members-org"),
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

    assert other_org_id != org_id

    # Unauthenticated -> 401.
    unauth = client.get(f"/api/v1/organizations/{org_id}/members")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "unauthorized"

    # OWNER, ADMIN, MEMBER -> 200 with scoped membership payloads.
    for caller_id in (owner_id, admin_id, member_id):
        resp = client.get(
            f"/api/v1/organizations/{org_id}/members",
            headers=_auth_headers(caller_id),
        )
        assert resp.status_code == 200
        items = resp.json()
        assert {(item["user_id"], item["role"]) for item in items} == {
            (str(owner_id), "OWNER"),
            (str(admin_id), "ADMIN"),
            (str(member_id), "MEMBER"),
        }
        assert all(item["organization_id"] == str(org_id) for item in items)
        assert str(outsider_id) not in {item["user_id"] for item in items}

    # Nonmember -> 403; nonexistent org -> 404; invalid UUID -> 422.
    nonmember = client.get(
        f"/api/v1/organizations/{org_id}/members",
        headers=_auth_headers(outsider_id),
    )
    assert nonmember.status_code == 403
    assert nonmember.json()["error"]["code"] == "forbidden"

    missing = client.get(
        f"/api/v1/organizations/{uuid.uuid4()}/members",
        headers=_auth_headers(owner_id),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"

    assert (
        client.get(
            "/api/v1/organizations/invalid-uuid/members",
            headers=_auth_headers(owner_id),
        ).status_code
        == 422
    )


def test_add_organization_member_role_matrix_and_validation(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """POST /organizations/{id}/members enforces OWNER/ADMIN add rules and error codes."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        owner_id = _seed_user(db, email="add-owner@example.com")
        admin_id = _seed_user(db, email="add-admin@example.com")
        member_id = _seed_user(db, email="add-member@example.com")
        outsider_id = _seed_user(db, email="add-outsider@example.com")
        invitee_a_id = _seed_user(db, email="add-invitee-a@example.com")
        invitee_b_id = _seed_user(db, email="add-invitee-b@example.com")
        invitee_c_id = _seed_user(db, email="add-invitee-c@example.com")
        invitee_d_id = _seed_user(db, email="add-invitee-d@example.com")
        inactive_id = _seed_user(db, email="add-inactive@example.com", is_active=False)

        org_id = create_organization(
            db,
            owner_id,
            OrganizationCreate(name="Add Member Org", slug="add-member-org"),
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

    # Unauthenticated -> 401.
    unauth = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(invitee_a_id), "role": "MEMBER"},
    )
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "unauthorized"

    # OWNER adds MEMBER and ADMIN -> 201.
    owner_add_member = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(invitee_a_id), "role": "MEMBER"},
        headers=_auth_headers(owner_id),
    )
    assert owner_add_member.status_code == 201
    assert owner_add_member.json()["role"] == "MEMBER"
    assert owner_add_member.json()["user_id"] == str(invitee_a_id)

    owner_add_admin = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(invitee_b_id), "role": "ADMIN"},
        headers=_auth_headers(owner_id),
    )
    assert owner_add_admin.status_code == 201
    assert owner_add_admin.json()["role"] == "ADMIN"

    # ADMIN adds MEMBER -> 201; ADMIN adding ADMIN -> 403.
    admin_add_member = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(invitee_c_id), "role": "MEMBER"},
        headers=_auth_headers(admin_id),
    )
    assert admin_add_member.status_code == 201
    assert admin_add_member.json()["role"] == "MEMBER"

    admin_add_admin = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(invitee_d_id), "role": "ADMIN"},
        headers=_auth_headers(admin_id),
    )
    assert admin_add_admin.status_code == 403
    assert admin_add_admin.json()["error"]["code"] == "forbidden"

    # MEMBER and nonmember -> 403.
    for forbidden_id in (member_id, outsider_id):
        resp = client.post(
            f"/api/v1/organizations/{org_id}/members",
            json={"user_id": str(invitee_d_id), "role": "MEMBER"},
            headers=_auth_headers(forbidden_id),
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"

    # OWNER role assignment & unknown extra fields -> 422.
    assert (
        client.post(
            f"/api/v1/organizations/{org_id}/members",
            json={"user_id": str(invitee_d_id), "role": "OWNER"},
            headers=_auth_headers(owner_id),
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/organizations/{org_id}/members",
            json={"user_id": str(invitee_d_id), "role": "MEMBER", "extra": "nope"},
            headers=_auth_headers(owner_id),
        ).status_code
        == 422
    )

    # Missing target user -> 404; inactive user -> 409; duplicate membership -> 409.
    missing_user = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(uuid.uuid4()), "role": "MEMBER"},
        headers=_auth_headers(owner_id),
    )
    assert missing_user.status_code == 404
    assert missing_user.json()["error"]["code"] == "not_found"

    inactive_resp = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(inactive_id), "role": "MEMBER"},
        headers=_auth_headers(owner_id),
    )
    assert inactive_resp.status_code == 409
    assert inactive_resp.json()["error"]["code"] == "conflict"

    duplicate_resp = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"user_id": str(invitee_a_id), "role": "ADMIN"},
        headers=_auth_headers(owner_id),
    )
    assert duplicate_resp.status_code == 409
    assert duplicate_resp.json()["error"]["code"] == "conflict"


def test_update_member_role_permissions_and_owner_protections(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """PATCH /organizations/{id}/members/{user_id} is OWNER-only and protects all OWNERs."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        owner1_id = _seed_user(db, email="role-owner1@example.com")
        owner2_id = _seed_user(db, email="role-owner2@example.com")
        admin_id = _seed_user(db, email="role-admin@example.com")
        member_id = _seed_user(db, email="role-member@example.com")
        outsider_id = _seed_user(db, email="role-outsider@example.com")

        org_id = create_organization(
            db,
            owner1_id,
            OrganizationCreate(name="Role Update Org", slug="role-update-org"),
        ).id
        other_org_id = create_organization(
            db,
            outsider_id,
            OrganizationCreate(name="Other Role Org", slug="other-role-org"),
        ).id
        db.add(
            OrganizationMembership(
                organization_id=org_id,
                user_id=owner2_id,
                role=OrganizationRole.OWNER,
            )
        )
        db.commit()
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=admin_id, role=OrganizationRole.ADMIN),
            actor_user_id=owner1_id,
        )
        add_membership(
            db,
            org_id,
            MembershipCreate(user_id=member_id, role=OrganizationRole.MEMBER),
            actor_user_id=owner1_id,
        )

    assert other_org_id != org_id

    # Unauthenticated -> 401.
    unauth = client.patch(
        f"/api/v1/organizations/{org_id}/members/{member_id}",
        json={"role": "ADMIN"},
    )
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "unauthorized"

    # OWNER promotes MEMBER -> ADMIN and demotes ADMIN -> MEMBER (200).
    promoted = client.patch(
        f"/api/v1/organizations/{org_id}/members/{member_id}",
        json={"role": "ADMIN"},
        headers=_auth_headers(owner1_id),
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "ADMIN"

    demoted = client.patch(
        f"/api/v1/organizations/{org_id}/members/{member_id}",
        json={"role": "MEMBER"},
        headers=_auth_headers(owner1_id),
    )
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "MEMBER"

    # ADMIN, MEMBER, nonmember -> 403.
    for forbidden_id in (admin_id, member_id, outsider_id):
        resp = client.patch(
            f"/api/v1/organizations/{org_id}/members/{member_id}",
            json={"role": "ADMIN"},
            headers=_auth_headers(forbidden_id),
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"

    # OWNER cannot promote MEMBER to OWNER, self-demote, or demote/modify another OWNER -> 409.
    for target_id, target_role in (
        (member_id, "OWNER"),
        (owner1_id, "ADMIN"),
        (owner1_id, "OWNER"),
        (owner2_id, "ADMIN"),
        (owner2_id, "OWNER"),
    ):
        conflict = client.patch(
            f"/api/v1/organizations/{org_id}/members/{target_id}",
            json={"role": target_role},
            headers=_auth_headers(owner1_id),
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "conflict"

    # Missing membership / cross-org target -> 404; invalid role/UUID -> 422.
    missing_member = client.patch(
        f"/api/v1/organizations/{org_id}/members/{outsider_id}",
        json={"role": "ADMIN"},
        headers=_auth_headers(owner1_id),
    )
    assert missing_member.status_code == 404
    assert missing_member.json()["error"]["code"] == "not_found"

    assert (
        client.patch(
            f"/api/v1/organizations/{org_id}/members/{member_id}",
            json={"role": "SUPERADMIN"},
            headers=_auth_headers(owner1_id),
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/organizations/{org_id}/members/not-a-uuid",
            json={"role": "ADMIN"},
            headers=_auth_headers(owner1_id),
        ).status_code
        == 422
    )


def test_remove_organization_member_permissions_and_owner_protections(
    org_client: tuple[TestClient, sessionmaker[Session], FakeAsyncRedis],
) -> None:
    """DELETE /organizations/{id}/members/{user_id} enforces role, self, and owner rules."""
    client, session_factory, _ = org_client
    with session_factory() as db:
        owner1_id = _seed_user(db, email="del-owner1@example.com")
        owner2_id = _seed_user(db, email="del-owner2@example.com")
        admin1_id = _seed_user(db, email="del-admin1@example.com")
        admin2_id = _seed_user(db, email="del-admin2@example.com")
        member1_id = _seed_user(db, email="del-member1@example.com")
        member2_id = _seed_user(db, email="del-member2@example.com")
        outsider_id = _seed_user(db, email="del-outsider@example.com")

        org_id = create_organization(
            db,
            owner1_id,
            OrganizationCreate(name="Delete Member Org", slug="delete-member-org"),
        ).id
        single_owner_org_id = create_organization(
            db,
            owner1_id,
            OrganizationCreate(name="Single Owner Org", slug="single-owner-org"),
        ).id
        db.add(
            OrganizationMembership(
                organization_id=org_id,
                user_id=owner2_id,
                role=OrganizationRole.OWNER,
            )
        )
        db.commit()
        for uid, role in (
            (admin1_id, OrganizationRole.ADMIN),
            (admin2_id, OrganizationRole.ADMIN),
            (member1_id, OrganizationRole.MEMBER),
            (member2_id, OrganizationRole.MEMBER),
        ):
            add_membership(
                db,
                org_id,
                MembershipCreate(user_id=uid, role=role),
                actor_user_id=owner1_id,
            )

    # Unauthenticated -> 401.
    unauth = client.delete(f"/api/v1/organizations/{org_id}/members/{member1_id}")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "unauthorized"

    # MEMBER and nonmember -> 403.
    for forbidden_id in (member1_id, outsider_id):
        resp = client.delete(
            f"/api/v1/organizations/{org_id}/members/{member2_id}",
            headers=_auth_headers(forbidden_id),
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"

    # ADMIN cannot self-remove, remove another ADMIN, or remove OWNER -> 403.
    for target_id in (admin1_id, admin2_id, owner1_id):
        resp = client.delete(
            f"/api/v1/organizations/{org_id}/members/{target_id}",
            headers=_auth_headers(admin1_id),
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "forbidden"

    # ADMIN can remove MEMBER -> 204.
    admin_del_member = client.delete(
        f"/api/v1/organizations/{org_id}/members/{member1_id}",
        headers=_auth_headers(admin1_id),
    )
    assert admin_del_member.status_code == 204
    assert admin_del_member.content == b""

    # OWNER cannot self-remove, remove another OWNER, or remove last OWNER -> 409.
    for target_org_id, target_user_id in (
        (org_id, owner1_id),
        (org_id, owner2_id),
        (single_owner_org_id, owner1_id),
    ):
        conflict = client.delete(
            f"/api/v1/organizations/{target_org_id}/members/{target_user_id}",
            headers=_auth_headers(owner1_id),
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "conflict"

    # OWNER can remove ADMIN and MEMBER -> 204.
    owner_del_admin = client.delete(
        f"/api/v1/organizations/{org_id}/members/{admin2_id}",
        headers=_auth_headers(owner1_id),
    )
    assert owner_del_admin.status_code == 204

    owner_del_member = client.delete(
        f"/api/v1/organizations/{org_id}/members/{member2_id}",
        headers=_auth_headers(owner1_id),
    )
    assert owner_del_member.status_code == 204

    # Missing target membership -> 404; invalid UUID -> 422.
    missing_del = client.delete(
        f"/api/v1/organizations/{org_id}/members/{member2_id}",
        headers=_auth_headers(owner1_id),
    )
    assert missing_del.status_code == 404
    assert missing_del.json()["error"]["code"] == "not_found"

    assert (
        client.delete(
            f"/api/v1/organizations/{org_id}/members/not-a-uuid",
            headers=_auth_headers(owner1_id),
        ).status_code
        == 422
    )

    # Confirm both OWNERs and admin1 remain intact.
    members_after = client.get(
        f"/api/v1/organizations/{org_id}/members",
        headers=_auth_headers(owner1_id),
    )
    assert members_after.status_code == 200
    assert {(item["user_id"], item["role"]) for item in members_after.json()} == {
        (str(owner1_id), "OWNER"),
        (str(owner2_id), "OWNER"),
        (str(admin1_id), "ADMIN"),
    }
