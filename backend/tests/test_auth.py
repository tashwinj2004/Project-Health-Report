"""
Tests for the auth router — register, login, /me, bad password, duplicate register.
"""

import uuid
import pytest

# Use a fresh suffix so parallel runs don't collide in Atlas
_SUFFIX = uuid.uuid4().hex[:8]
USERNAME = f"testuser_{_SUFFIX}"
PASSWORD = "S3cur3P@ss!"


@pytest.fixture(scope="module")
def client(shared_client):
    """Reuse the session-scoped client."""
    return shared_client


class TestAuth:
    def test_register_success(self, client):
        resp = client.post("/auth/register", json={"username": USERNAME, "password": PASSWORD})
        assert resp.status_code == 201
        assert resp.json()["username"] == USERNAME

    def test_duplicate_register_400(self, client):
        resp = client.post("/auth/register", json={"username": USERNAME, "password": PASSWORD})
        assert resp.status_code == 400

    def test_login_success(self, client):
        resp = client.post(
            "/auth/token",
            data={"username": USERNAME, "password": PASSWORD},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

    def test_login_bad_password_401(self, client):
        resp = client.post(
            "/auth/token",
            data={"username": USERNAME, "password": "wrongpassword"},
        )
        assert resp.status_code == 401

    def test_me_endpoint(self, client):
        token_resp = client.post(
            "/auth/token",
            data={"username": USERNAME, "password": PASSWORD},
        )
        token = token_resp.json()["access_token"]
        resp = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["username"] == USERNAME

    def test_me_without_token_401(self, client):
        resp = client.get("/auth/me")
        assert resp.status_code == 401

    def test_health_endpoint(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert "status" in resp.json()
