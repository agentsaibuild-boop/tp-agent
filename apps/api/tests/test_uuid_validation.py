"""Tests for UUID validation: invalid UUIDs in path params must return 404, not 500."""
import pytest
from httpx import AsyncClient
from tests.conftest import auth_headers

_PROJECT_PAYLOAD = {
    "name": "UUID Validation Test",
    "location": "Varna",
}

INVALID_UUIDS = ["not-a-uuid", "12345", "abc", ""]


async def _create_project(client: AsyncClient, headers: dict) -> str:
    resp = await client.post("/projects/", json=_PROJECT_PAYLOAD, headers=headers)
    assert resp.status_code == 201
    return resp.json()["id"]


# ---------------------------------------------------------------------------
# GET /projects/{project_id}  — invalid UUID
# ---------------------------------------------------------------------------

async def test_get_project_invalid_uuid(client: AsyncClient):
    headers = await auth_headers(client, "uuid_test@example.com")
    resp = await client.get("/projects/not-a-uuid", headers=headers)
    assert resp.status_code == 404


async def test_get_project_invalid_uuid_numeric(client: AsyncClient):
    headers = await auth_headers(client, "uuid_test2@example.com")
    resp = await client.get("/projects/12345", headers=headers)
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /projects/{project_id}/files/{file_id}/status — invalid UUIDs
# ---------------------------------------------------------------------------

async def test_file_status_invalid_file_uuid(client: AsyncClient):
    headers = await auth_headers(client, "file_uuid@example.com")
    pid = await _create_project(client, headers)
    resp = await client.get(f"/projects/{pid}/files/not-a-uuid/status", headers=headers)
    assert resp.status_code == 404


async def test_file_status_invalid_project_uuid(client: AsyncClient):
    headers = await auth_headers(client, "file_uuid2@example.com")
    # invalid project_id — caught by verify_project_access first
    resp = await client.get("/projects/not-a-uuid/files/12345/status", headers=headers)
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# GET /projects/{project_id}/drafting/{section_uid} — invalid section_uid
# ---------------------------------------------------------------------------

async def test_get_generation_invalid_section_uuid(client: AsyncClient):
    headers = await auth_headers(client, "draft_uuid@example.com")
    pid = await _create_project(client, headers)
    resp = await client.get(f"/projects/{pid}/drafting/not-a-uuid", headers=headers)
    assert resp.status_code == 404


async def test_get_generation_valid_uuid_no_generation(client: AsyncClient):
    """Valid UUID that doesn't exist → 404 (not 500)."""
    import uuid
    headers = await auth_headers(client, "draft_uuid2@example.com")
    pid = await _create_project(client, headers)
    resp = await client.get(f"/projects/{pid}/drafting/{uuid.uuid4()}", headers=headers)
    assert resp.status_code == 404
