"""Integration tests for auth, refresh rotation, workspaces, and role boundaries."""

import pytest
from httpx import AsyncClient


async def register_user(
    client: AsyncClient, email: str, name: str, password: str = "Pass1234!"
) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": password},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_auth_lifecycle_and_refresh_reuse_revocation(client: AsyncClient) -> None:
    reg = await register_user(client, "alice@example.com", "Alice")
    access_1 = reg["access_token"]
    refresh_1 = reg["refresh_token"]

    me_resp = await client.get("/api/v1/auth/me", headers=auth_headers(access_1))
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"

    # Rotate refresh token
    ref_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert ref_resp.status_code == 200
    refresh_2 = ref_resp.json()["refresh_token"]
    assert refresh_2 != refresh_1

    # Reusing refresh_1 must trigger family revocation
    reuse_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert reuse_resp.status_code == 401
    assert reuse_resp.json()["error"]["code"] == "refresh_token_reused"

    # Subsequent refresh_2 is also revoked due to family compromise
    post_reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert post_reuse.status_code == 401


@pytest.mark.asyncio
async def test_workspace_creation_membership_and_non_member_404(client: AsyncClient) -> None:
    alice = await register_user(client, "alice2@example.com", "Alice")
    bob = await register_user(client, "bob2@example.com", "Bob")

    ws_resp = await client.post(
        "/api/v1/workspaces",
        json={"name": "Engineering Knowledge"},
        headers=auth_headers(alice["access_token"]),
    )
    assert ws_resp.status_code == 201
    ws_id = ws_resp.json()["id"]

    # Non-member Bob must receive 404 (never 403)
    bob_get = await client.get(
        f"/api/v1/workspaces/{ws_id}", headers=auth_headers(bob["access_token"])
    )
    assert bob_get.status_code == 404

    # Alice adds Bob as member
    add_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": "bob2@example.com", "role": "member"},
        headers=auth_headers(alice["access_token"]),
    )
    assert add_resp.status_code == 201

    bob_get_after = await client.get(
        f"/api/v1/workspaces/{ws_id}", headers=auth_headers(bob["access_token"])
    )
    assert bob_get_after.status_code == 200
    assert bob_get_after.json()["role"] == "member"
