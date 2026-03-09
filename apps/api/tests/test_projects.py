"""Tests for /projects endpoints: ownership, CRUD, auth guards."""
import pytest
from httpx import AsyncClient
from tests.conftest import auth_headers


_PROJECT_PAYLOAD = {
    "name": "Test TP Project",
    "location": "Sofia",
    "description": "A test project",
}


async def test_create_project_authenticated(client: AsyncClient):
    headers = await auth_headers(client, "creator@example.com")
    resp = await client.post("/projects/", json=_PROJECT_PAYLOAD, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test TP Project"
    assert "id" in data


async def test_create_project_unauthenticated(client: AsyncClient):
    resp = await client.post("/projects/", json=_PROJECT_PAYLOAD)
    assert resp.status_code == 401


async def test_list_projects_only_own(client: AsyncClient):
    """Users must only see their own projects, not other users'."""
    headers_a = await auth_headers(client, "usera@example.com", display_name="User A")
    headers_b = await auth_headers(client, "userb@example.com", display_name="User B")

    # User A creates a project
    resp = await client.post("/projects/", json={**_PROJECT_PAYLOAD, "name": "A's Project"}, headers=headers_a)
    assert resp.status_code == 201

    # User B creates a project
    resp = await client.post("/projects/", json={**_PROJECT_PAYLOAD, "name": "B's Project"}, headers=headers_b)
    assert resp.status_code == 201

    # User A should only see their own project
    resp = await client.get("/projects/", headers=headers_a)
    assert resp.status_code == 200
    projects_a = resp.json()
    assert len(projects_a) == 1
    assert projects_a[0]["name"] == "A's Project"

    # User B should only see their own project
    resp = await client.get("/projects/", headers=headers_b)
    assert resp.status_code == 200
    projects_b = resp.json()
    assert len(projects_b) == 1
    assert projects_b[0]["name"] == "B's Project"


async def test_get_own_project(client: AsyncClient):
    headers = await auth_headers(client, "owner@example.com")
    create_resp = await client.post("/projects/", json=_PROJECT_PAYLOAD, headers=headers)
    project_id = create_resp.json()["id"]

    resp = await client.get(f"/projects/{project_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == project_id


async def test_get_other_users_project_is_forbidden(client: AsyncClient):
    """User B must receive 403 when fetching User A's project."""
    headers_a = await auth_headers(client, "owner2@example.com", display_name="Owner A")
    headers_b = await auth_headers(client, "intruder@example.com", display_name="Intruder")

    create_resp = await client.post("/projects/", json=_PROJECT_PAYLOAD, headers=headers_a)
    project_id = create_resp.json()["id"]

    resp = await client.get(f"/projects/{project_id}", headers=headers_b)
    assert resp.status_code == 403


async def test_get_project_not_found(client: AsyncClient):
    headers = await auth_headers(client, "finder@example.com")
    import uuid
    resp = await client.get(f"/projects/{uuid.uuid4()}", headers=headers)
    assert resp.status_code == 404


async def test_list_projects_unauthenticated(client: AsyncClient):
    resp = await client.get("/projects/")
    assert resp.status_code == 401
