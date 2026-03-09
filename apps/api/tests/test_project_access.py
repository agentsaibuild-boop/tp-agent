"""Tests for verify_project_access: ownership enforcement on all project-scoped routers.

Every project-scoped endpoint must:
  - Return 401 for unauthenticated requests.
  - Return 403 when the requesting user does not own the project.
  - Allow the owner through (2xx or the router's normal status code).
"""
import uuid
from httpx import AsyncClient
from tests.conftest import auth_headers

_PROJECT_PAYLOAD = {
    "name": "Ownership Test Project",
    "location": "Plovdiv",
    "description": "Used in access-control tests",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _create_project(client: AsyncClient, headers: dict) -> str:
    resp = await client.post("/projects/", json=_PROJECT_PAYLOAD, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _setup_two_users(client: AsyncClient):
    """Returns (owner_headers, intruder_headers, project_id owned by owner)."""
    owner_headers = await auth_headers(client, "owner@access.test", display_name="Owner")
    intruder_headers = await auth_headers(client, "intruder@access.test", display_name="Intruder")
    project_id = await _create_project(client, owner_headers)
    return owner_headers, intruder_headers, project_id


# ---------------------------------------------------------------------------
# Files router  GET /projects/{id}/files/
# ---------------------------------------------------------------------------

async def test_files_unauthenticated(client: AsyncClient):
    owner_headers = await auth_headers(client, "own_f@access.test", display_name="O")
    pid = await _create_project(client, owner_headers)
    resp = await client.get(f"/projects/{pid}/files/")
    assert resp.status_code == 401


async def test_files_forbidden_for_non_owner(client: AsyncClient):
    _, intruder_headers, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/files/", headers=intruder_headers)
    assert resp.status_code == 403


async def test_files_list_allowed_for_owner(client: AsyncClient):
    owner_headers, _, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/files/", headers=owner_headers)
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Outline router  GET /projects/{id}/outline/
# ---------------------------------------------------------------------------

async def test_outline_unauthenticated(client: AsyncClient):
    owner_headers = await auth_headers(client, "own_o@access.test", display_name="O")
    pid = await _create_project(client, owner_headers)
    resp = await client.get(f"/projects/{pid}/outline/")
    assert resp.status_code == 401


async def test_outline_forbidden_for_non_owner(client: AsyncClient):
    _, intruder_headers, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/outline/", headers=intruder_headers)
    assert resp.status_code == 403


async def test_outline_allowed_for_owner(client: AsyncClient):
    owner_headers, _, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/outline/", headers=owner_headers)
    # 200 (outline exists with defaults) or 404 (no outline yet) – both mean auth passed
    assert resp.status_code in (200, 404)


# ---------------------------------------------------------------------------
# Schedule router  GET /projects/{id}/schedule/
# ---------------------------------------------------------------------------

async def test_schedule_unauthenticated(client: AsyncClient):
    owner_headers = await auth_headers(client, "own_s@access.test", display_name="O")
    pid = await _create_project(client, owner_headers)
    resp = await client.get(f"/projects/{pid}/schedule/")
    assert resp.status_code == 401


async def test_schedule_forbidden_for_non_owner(client: AsyncClient):
    _, intruder_headers, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/schedule/", headers=intruder_headers)
    assert resp.status_code == 403


async def test_schedule_allowed_for_owner(client: AsyncClient):
    owner_headers, _, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/schedule/", headers=owner_headers)
    assert resp.status_code in (200, 404)


# ---------------------------------------------------------------------------
# Chat router  POST /projects/{id}/chat/
# ---------------------------------------------------------------------------

async def test_chat_unauthenticated(client: AsyncClient):
    owner_headers = await auth_headers(client, "own_c@access.test", display_name="O")
    pid = await _create_project(client, owner_headers)
    resp = await client.post(f"/projects/{pid}/chat/", json={"message": "hello"})
    assert resp.status_code == 401


async def test_chat_forbidden_for_non_owner(client: AsyncClient):
    _, intruder_headers, pid = await _setup_two_users(client)
    resp = await client.post(
        f"/projects/{pid}/chat/",
        json={"message": "hello"},
        headers=intruder_headers,
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Legislation router  GET /projects/{id}/legislation/
# ---------------------------------------------------------------------------

async def test_legislation_unauthenticated(client: AsyncClient):
    owner_headers = await auth_headers(client, "own_l@access.test", display_name="O")
    pid = await _create_project(client, owner_headers)
    resp = await client.get(f"/projects/{pid}/legislation/")
    assert resp.status_code == 401


async def test_legislation_forbidden_for_non_owner(client: AsyncClient):
    _, intruder_headers, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/legislation/", headers=intruder_headers)
    assert resp.status_code == 403


async def test_legislation_allowed_for_owner(client: AsyncClient):
    owner_headers, _, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/legislation/", headers=owner_headers)
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Drafting router  POST /projects/{id}/drafting/generate
# (no locked outline/schedule → 409 for owner, but 401/403 checked first)
# ---------------------------------------------------------------------------

async def test_drafting_unauthenticated(client: AsyncClient):
    owner_headers = await auth_headers(client, "own_d@access.test", display_name="O")
    pid = await _create_project(client, owner_headers)
    resp = await client.post(
        f"/projects/{pid}/drafting/generate",
        json={"section_uid": "s1", "variant": "A"},
    )
    assert resp.status_code == 401


async def test_drafting_forbidden_for_non_owner(client: AsyncClient):
    _, intruder_headers, pid = await _setup_two_users(client)
    resp = await client.post(
        f"/projects/{pid}/drafting/generate",
        json={"section_uid": "s1", "variant": "A"},
        headers=intruder_headers,
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Export router  GET /projects/{id}/export/precheck
# ---------------------------------------------------------------------------

async def test_export_unauthenticated(client: AsyncClient):
    owner_headers = await auth_headers(client, "own_e@access.test", display_name="O")
    pid = await _create_project(client, owner_headers)
    resp = await client.get(f"/projects/{pid}/export/precheck")
    assert resp.status_code == 401


async def test_export_forbidden_for_non_owner(client: AsyncClient):
    _, intruder_headers, pid = await _setup_two_users(client)
    resp = await client.get(f"/projects/{pid}/export/precheck", headers=intruder_headers)
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Admin user bypasses ownership check
# ---------------------------------------------------------------------------

async def test_admin_can_access_any_project(client: AsyncClient, db_session):
    """An is_admin user must be allowed through verify_project_access even without ownership."""
    from app.models.user import User
    from app.core.auth import create_access_token
    import uuid as _uuid

    # Create owner + project via API
    owner_headers = await auth_headers(client, "own_adm@access.test", display_name="Owner")
    pid = await _create_project(client, owner_headers)

    # Create admin user directly in DB
    admin_id = _uuid.uuid4()
    admin_email = "admin@access.test"
    admin = User(
        id=admin_id,
        email=admin_email,
        hashed_password="irrelevant",
        display_name="Admin",
        is_active=True,
        is_admin=True,
    )
    db_session.add(admin)
    await db_session.commit()

    admin_token = create_access_token(str(admin_id), admin_email)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    resp = await client.get(f"/projects/{pid}/files/", headers=admin_headers)
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# Invalid / non-existent project UUID
# ---------------------------------------------------------------------------

async def test_nonexistent_project_returns_404(client: AsyncClient):
    headers = await auth_headers(client, "nobody@access.test", display_name="Nobody")
    resp = await client.get(f"/projects/{uuid.uuid4()}/files/", headers=headers)
    assert resp.status_code == 404


async def test_invalid_uuid_returns_404(client: AsyncClient):
    headers = await auth_headers(client, "badid@access.test", display_name="BadId")
    resp = await client.get("/projects/not-a-uuid/files/", headers=headers)
    assert resp.status_code == 404
