"""
Tests for Backend Core API.
Stage A: User sync and activity logging.
"""

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from services.backend_core.__main__ import app
from common import init_database, close_database, get_async_session
from common.database import User, ActivityLog, BotType


@pytest_asyncio.fixture
async def setup_db():
    """Initialize database and clean tables before tests."""
    await init_database()
    
    # Clean up tables for fresh test data
    from sqlalchemy import delete
    
    async with get_async_session() as session:
        await session.execute(delete(ActivityLog))
        await session.execute(delete(User))
        await session.commit()
    
    yield
    await close_database()


@pytest_asyncio.fixture
async def client():
    """Create async HTTP client for testing."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_sync_user_create_new(client, setup_db):
    """Test creating new user via sync-user endpoint."""
    response = await client.post(
        "/internal/sync-user",
        json={
            "telegram_id": 123456789,
            "username": "testuser",
            "full_name": "Test User",
            "language_code": "en",
            "bot_source": "downloader",
        },
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert data["telegram_id"] == 123456789
    assert data["is_new"] is True
    assert data["is_blocked"] is False
    assert data["user_id"] > 0


@pytest.mark.asyncio
async def test_sync_user_update_existing(client, setup_db):
    """Test updating existing user via sync-user endpoint."""
    # First create
    response1 = await client.post(
        "/internal/sync-user",
        json={
            "telegram_id": 987654321,
            "username": "oldname",
            "full_name": "Old Name",
            "language_code": "en",
            "bot_source": "downloader",
        },
    )
    
    assert response1.status_code == 200
    user_id = response1.json()["user_id"]
    
    # Then update
    response2 = await client.post(
        "/internal/sync-user",
        json={
            "telegram_id": 987654321,
            "username": "newname",
            "full_name": "New Name",
            "language_code": "ru",
            "bot_source": "downloader",
        },
    )
    
    assert response2.status_code == 200
    data = response2.json()
    
    assert data["user_id"] == user_id  # Same user
    assert data["is_new"] is False  # Not new


@pytest.mark.asyncio
async def test_log_event(client, setup_db):
    """Test logging user activity."""
    # First create user
    await client.post(
        "/internal/sync-user",
        json={
            "telegram_id": 111222333,
            "username": "logger",
            "full_name": "Logger User",
            "language_code": "en",
            "bot_source": "downloader",
        },
    )
    
    # Log event
    response = await client.post(
        "/internal/log-event",
        json={
            "telegram_id": 111222333,
            "bot_name": "downloader",
            "action_type": "download",
            "action_data": '{"url": "https://youtube.com/watch?v=test"}',
        },
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert data["success"] is True
    assert data["log_id"] > 0


@pytest.mark.asyncio
async def test_log_event_user_not_found(client, setup_db):
    """Test logging event for non-existent user."""
    response = await client.post(
        "/internal/log-event",
        json={
            "telegram_id": 999999999,  # Non-existent
            "bot_name": "downloader",
            "action_type": "download",
        },
    )
    
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_mark_user_blocked(client, setup_db):
    """Test marking user as blocked."""
    # Create user
    response1 = await client.post(
        "/internal/sync-user",
        json={
            "telegram_id": 444555666,
            "username": "blocker",
            "full_name": "Blocker User",
            "language_code": "en",
            "bot_source": "downloader",
        },
    )
    
    assert response1.json()["is_blocked"] is False
    
    # Mark as blocked
    response2 = await client.post(
        "/internal/users/mark-blocked",
        params={"telegram_id": 444555666},
    )
    
    assert response2.status_code == 200
    
    # Verify blocked status on next sync
    response3 = await client.post(
        "/internal/sync-user",
        json={
            "telegram_id": 444555666,
            "username": "blocker",
            "full_name": "Blocker User",
            "language_code": "en",
            "bot_source": "downloader",
        },
    )
    
    assert response3.json()["is_blocked"] is True


@pytest.mark.asyncio
async def test_health_check(client, setup_db):
    """Test health check endpoint."""
    response = await client.get("/internal/health")
    
    assert response.status_code == 200
    data = response.json()
    
    assert data["status"] in ["healthy", "degraded"]
    assert data["database"] in ["ok", "error"]
    assert data["redis"] in ["ok", "error"]


@pytest.mark.asyncio
async def test_stats_summary(client, setup_db):
    """Test stats summary endpoint."""
    # Create some users first
    for i in range(3):
        await client.post(
            "/internal/sync-user",
            json={
                "telegram_id": 700000000 + i,
                "username": f"statuser{i}",
                "full_name": f"Stat User {i}",
                "language_code": "en",
                "bot_source": "downloader",
            },
        )
    
    response = await client.get("/admin/stats/summary")
    
    assert response.status_code == 200
    data = response.json()
    
    assert data["total_users"] >= 3
    assert "active_24h" in data
    assert "blocked_users" in data

