"""
Tests for drafting 409 guard: both /generate and /generate-all must reject
requests when outline or schedule is not locked.
"""
from __future__ import annotations
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from tests.conftest import auth_headers


async def _create_project(client: AsyncClient, headers: dict) -> str:
    resp = await client.post("/projects/", json={"name": "Guard Test Project"}, headers=headers)
    assert resp.status_code == 201
    return resp.json()["id"]


async def _insert_outline(db_session, project_id: str, locked: bool):
    section_uid = str(uuid.uuid4())
    outline_json = {
        "project_profile": {},
        "sections": [
            {"section_uid": section_uid, "title": "Introduction", "children": []}
        ],
    }
    await db_session.execute(text("""
        INSERT INTO tp_outlines (id, project_id, version, outline_json, status_locked, created_at)
        VALUES (:id, :project_id, 1, :outline_json::jsonb, :locked, NOW())
    """), {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "outline_json": __import__("json").dumps(outline_json),
        "locked": locked,
    })
    await db_session.commit()
    return section_uid


async def _insert_schedule(db_session, project_id: str, locked: bool):
    snapshot_id = str(uuid.uuid4())
    dummy_file_id = str(uuid.uuid4())
    # Insert a schedule snapshot first (FK dependency)
    await db_session.execute(text("""
        INSERT INTO schedule_snapshots (id, project_id, file_id, file_hash, status, created_at)
        VALUES (:id, :project_id, :file_id, 'deadbeef', 'processed', NOW())
    """), {"id": snapshot_id, "project_id": project_id, "file_id": dummy_file_id})
    await db_session.execute(text("""
        INSERT INTO schedule_normalized (id, project_id, schedule_snapshot_id, version, schedule_json, status_locked, created_at)
        VALUES (:id, :project_id, :snap_id, 1, '{}', :locked, NOW())
    """), {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "snap_id": snapshot_id,
        "locked": locked,
    })
    await db_session.commit()


async def test_generate_section_requires_locked_outline(client: AsyncClient, db_session):
    headers = await auth_headers(client, "guard1@example.com")
    project_id = await _create_project(client, headers)

    # Outline not locked, schedule not present
    section_uid = await _insert_outline(db_session, project_id, locked=False)

    resp = await client.post(
        f"/projects/{project_id}/drafting/generate",
        json={"section_uid": section_uid, "variant": "A"},
        headers=headers,
    )
    assert resp.status_code == 409
    assert "заключена" in resp.json()["detail"].lower() or "locked" in resp.json()["detail"].lower()


async def test_generate_section_requires_locked_schedule(client: AsyncClient, db_session):
    headers = await auth_headers(client, "guard2@example.com")
    project_id = await _create_project(client, headers)

    # Outline locked, schedule not locked
    section_uid = await _insert_outline(db_session, project_id, locked=True)
    await _insert_schedule(db_session, project_id, locked=False)

    resp = await client.post(
        f"/projects/{project_id}/drafting/generate",
        json={"section_uid": section_uid, "variant": "A"},
        headers=headers,
    )
    assert resp.status_code == 409
    assert "график" in resp.json()["detail"].lower() or "schedule" in resp.json()["detail"].lower()


async def test_generate_all_requires_locked_outline(client: AsyncClient, db_session):
    headers = await auth_headers(client, "guard3@example.com")
    project_id = await _create_project(client, headers)

    await _insert_outline(db_session, project_id, locked=False)

    resp = await client.post(
        f"/projects/{project_id}/drafting/generate-all",
        json={"variant": "A", "force": False},
        headers=headers,
    )
    assert resp.status_code == 409


async def test_generate_all_requires_locked_schedule(client: AsyncClient, db_session):
    headers = await auth_headers(client, "guard4@example.com")
    project_id = await _create_project(client, headers)

    await _insert_outline(db_session, project_id, locked=True)
    await _insert_schedule(db_session, project_id, locked=False)

    resp = await client.post(
        f"/projects/{project_id}/drafting/generate-all",
        json={"variant": "A", "force": False},
        headers=headers,
    )
    assert resp.status_code == 409


async def test_generate_unauthenticated(client: AsyncClient):
    project_id = str(uuid.uuid4())
    resp = await client.post(
        f"/projects/{project_id}/drafting/generate",
        json={"section_uid": str(uuid.uuid4()), "variant": "A"},
    )
    assert resp.status_code == 401
