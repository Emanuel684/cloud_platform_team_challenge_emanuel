"""
Tests for POST /api/auth/login and POST /api/auth/register
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient, owner_user):
    resp = await client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "admin123"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient, owner_user):
    resp = await client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "wrongpassword"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_user(client: AsyncClient):
    resp = await client.post(
        "/api/auth/login",
        data={"username": "nobody", "password": "pass"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_no_token(client: AsyncClient):
    resp = await client.get("/api/tasks")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_invalid_token(client: AsyncClient):
    resp = await client.get(
        "/api/tasks",
        headers={"Authorization": "Bearer invalid.token.here"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_get_me(client: AsyncClient, owner_token: str):
    resp = await client.get(
        "/api/users/me",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["username"] == "admin"
    assert body["role"] == "owner"


# ── Register ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_register_success(client: AsyncClient):
    resp = await client.post(
        "/api/auth/register",
        json={
            "username": "newuser",
            "email": "new@test.local",
            "password": "secret123",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["username"] == "newuser"
    assert body["email"] == "new@test.local"
    assert body["role"] == "member"
    assert body["is_active"] is True
    assert "id" in body


@pytest.mark.asyncio
async def test_register_then_login(client: AsyncClient):
    await client.post(
        "/api/auth/register",
        json={
            "username": "logintest",
            "email": "lt@test.local",
            "password": "secret123",
        },
    )
    resp = await client.post(
        "/api/auth/login",
        data={"username": "logintest", "password": "secret123"},
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_register_duplicate_username(client: AsyncClient, owner_user):
    resp = await client.post(
        "/api/auth/register",
        json={
            "username": "admin",
            "email": "other@test.local",
            "password": "secret123",
        },
    )
    assert resp.status_code == 409
    assert "Username already taken" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient, owner_user):
    resp = await client.post(
        "/api/auth/register",
        json={
            "username": "unique",
            "email": "admin@test.local",
            "password": "secret123",
        },
    )
    assert resp.status_code == 409
    assert "Email already registered" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_register_short_password(client: AsyncClient):
    resp = await client.post(
        "/api/auth/register",
        json={"username": "newuser", "email": "new@test.local", "password": "abc"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_short_username(client: AsyncClient):
    resp = await client.post(
        "/api/auth/register",
        json={"username": "ab", "email": "new@test.local", "password": "secret123"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_register_invalid_email(client: AsyncClient):
    resp = await client.post(
        "/api/auth/register",
        json={"username": "newuser", "email": "not-an-email", "password": "secret123"},
    )
    assert resp.status_code == 422
