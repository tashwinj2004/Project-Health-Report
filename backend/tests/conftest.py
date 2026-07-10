"""
Package-level conftest for backend tests.
Provides a single shared TestClient and auth helpers to avoid
Motor event-loop collisions between test modules.
"""

import uuid
import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture(scope="session")
def shared_client():
    """One TestClient for the whole test session — created before any Motor usage."""
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="session")
def shared_token(shared_client):
    """Session-scoped JWT token — obtained via the shared_client."""
    suffix = uuid.uuid4().hex[:8]
    uname = f"shared_{suffix}"
    pw = "SharedPa$$1"
    reg = shared_client.post("/auth/register", json={"username": uname, "password": pw})
    resp = shared_client.post("/auth/token", data={"username": uname, "password": pw})
    if resp.status_code != 200:
        # If login fails (server error), re-register with a different name and retry once
        suffix2 = uuid.uuid4().hex[:8]
        uname2 = f"shared_{suffix2}"
        shared_client.post("/auth/register", json={"username": uname2, "password": pw})
        resp = shared_client.post("/auth/token", data={"username": uname2, "password": pw})
    assert resp.status_code == 200, f"Shared login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="session")
def shared_headers(shared_token):
    return {"Authorization": f"Bearer {shared_token}"}
