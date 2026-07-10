"""
Tests for backend/database.py
Validates that ping_database() returns True against the configured Atlas cluster.
"""

import pytest
from motor.motor_asyncio import AsyncIOMotorDatabase

from backend.database import get_database, ping_database


@pytest.mark.asyncio
async def test_ping_database_returns_true():
    """ping_database() must return True when Atlas is reachable."""
    import backend.database as db_module
    # Only reset if the client is bound to a different loop (avoids cross-test contamination)
    import asyncio
    current_loop = asyncio.get_event_loop()
    if db_module._client is not None:
        try:
            # Quick check: if it works, no need to reset
            result = await db_module.ping_database()
            assert result is True
            return
        except Exception:
            db_module._client = None

    result = await ping_database()
    assert result is True, (
        "MongoDB Atlas ping returned False — check MONGODB_ATLAS_URI in .env"
    )


@pytest.mark.asyncio
async def test_get_database_returns_correct_type():
    """get_database() must return an AsyncIOMotorDatabase instance."""
    db = get_database()
    assert isinstance(db, AsyncIOMotorDatabase)


@pytest.mark.asyncio
async def test_collections_accessible():
    """All required collections should be accessible (no error on reference)."""
    from backend.database import (
        COLLECTION_HEALTH_REPORTS,
        COLLECTION_JOBS,
        COLLECTION_PROJECTS,
        COLLECTION_SCHEDULER_LOGS,
        COLLECTION_USERS,
    )

    db = get_database()
    for name in (
        COLLECTION_USERS,
        COLLECTION_PROJECTS,
        COLLECTION_HEALTH_REPORTS,
        COLLECTION_JOBS,
        COLLECTION_SCHEDULER_LOGS,
    ):
        col = db[name]
        assert col is not None
