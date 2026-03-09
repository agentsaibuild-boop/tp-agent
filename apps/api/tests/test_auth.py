"""Tests for /auth endpoints: register, login, /me."""
import pytest
from httpx import AsyncClient
from tests.conftest import register_user, auth_headers


async def test_register_success(client: AsyncClient):
    resp = await client.post("/auth/register", json={
        "email": "alice@example.com",
        "password": "securepass",
        "display_name": "Alice",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "alice@example.com"
    assert data["display_name"] == "Alice"
    assert "access_token" in data
    assert data["token_type"] == "bearer"


async def test_register_duplicate_email(client: AsyncClient):
    payload = {"email": "dup@example.com", "password": "password123", "display_name": "Dup"}
    await client.post("/auth/register", json=payload)
    resp = await client.post("/auth/register", json=payload)
    assert resp.status_code == 409


async def test_register_short_password(client: AsyncClient):
    resp = await client.post("/auth/register", json={
        "email": "short@example.com",
        "password": "abc",
        "display_name": "Short",
    })
    assert resp.status_code == 422


async def test_login_success(client: AsyncClient):
    await register_user(client, "login@example.com", "password123", "Login User")
    resp = await client.post("/auth/token", data={
        "username": "login@example.com",
        "password": "password123",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["email"] == "login@example.com"


async def test_login_wrong_password(client: AsyncClient):
    await register_user(client, "wrong@example.com", "password123", "Wrong")
    resp = await client.post("/auth/token", data={
        "username": "wrong@example.com",
        "password": "badpassword",
    })
    assert resp.status_code == 401


async def test_login_unknown_user(client: AsyncClient):
    resp = await client.post("/auth/token", data={
        "username": "nobody@example.com",
        "password": "password123",
    })
    assert resp.status_code == 401


async def test_me_authenticated(client: AsyncClient):
    headers = await auth_headers(client, "me@example.com", "password123", "Me User")
    resp = await client.get("/auth/me", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "me@example.com"
    assert data["display_name"] == "Me User"
    assert "id" in data


async def test_me_unauthenticated(client: AsyncClient):
    resp = await client.get("/auth/me")
    assert resp.status_code == 401


async def test_me_invalid_token(client: AsyncClient):
    resp = await client.get("/auth/me", headers={"Authorization": "Bearer notavalidtoken"})
    assert resp.status_code == 401
