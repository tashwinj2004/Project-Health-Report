"""
Async MongoDB connection layer using Motor (AsyncIOMotorClient).
All collection names are centralised here — change once, reflected everywhere.
"""

from __future__ import annotations

import logging
from typing import AsyncGenerator

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from backend.config import settings

logger = logging.getLogger(__name__)

# Collection name constants
COLLECTION_USERS = "users"
COLLECTION_PROJECTS = "projects"
COLLECTION_HEALTH_REPORTS = "health_reports"
COLLECTION_JOBS = "jobs"
COLLECTION_SCHEDULER_LOGS = "scheduler_logs"

# Module-level client — initialised lazily on first use
_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    """Return (and lazily create) the shared Motor client."""
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(
            settings.mongodb_atlas_uri,
            serverSelectionTimeoutMS=10_000,
        )
    return _client


def get_database() -> AsyncIOMotorDatabase:
    """
    FastAPI dependency — returns the target database.

    Usage:
        db: AsyncIOMotorDatabase = Depends(get_database)
    """
    return get_client()[settings.mongodb_db_name]


async def ping_database() -> bool:
    """
    Health-check coroutine.
    Returns True when MongoDB Atlas responds to a ping, False otherwise.
    """
    try:
        client = get_client()
        await client.admin.command("ping")
        logger.info("MongoDB ping: OK")
        return True
    except Exception as exc:
        logger.error("MongoDB ping failed: %s", exc)
        return False


async def close_database() -> None:
    """Close the Motor client gracefully (called on FastAPI shutdown)."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
        logger.info("MongoDB connection closed")
