"""
Tests for Ads functionality.
Stage A: Footer ads management.
"""

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from services.backend_core.__main__ import app
from common import init_database, close_database


@pytest_asyncio.fixture
async def setup_db():
    """Initialize database and clean ads table before tests."""
    await init_database()
    
    # Clean up ads table for fresh test data
    from common import get_async_session
    from common.database import AdConfig
    from sqlalchemy import delete
    
    async with get_async_session() as session:
        await session.execute(delete(AdConfig))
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
async def test_create_ad(client, setup_db):
    """Test creating new ad config."""
    response = await client.post(
        "/admin/ads/footer",
        json={
            "bot_type": "all",
            "footer_text": "🔥 Test Ad - Subscribe @testchannel",
            "is_active": True,
            "priority": 10,
        },
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert data["id"] > 0
    assert data["bot_type"] == "all"
    assert data["footer_text"] == "🔥 Test Ad - Subscribe @testchannel"
    assert data["is_active"] is True
    assert data["priority"] == 10


@pytest.mark.asyncio
async def test_get_footer_ad(client, setup_db):
    """Test getting footer ad text."""
    # Create ad first
    await client.post(
        "/admin/ads/footer",
        json={
            "bot_type": "downloader",
            "footer_text": "📥 Download more at @downloaderbot",
            "is_active": True,
            "priority": 5,
        },
    )
    
    # Get ad
    response = await client.get(
        "/internal/ads/footer",
        params={"bot_type": "downloader"},
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert data["is_active"] is True
    assert "downloaderbot" in data["text"]


@pytest.mark.asyncio
async def test_get_footer_ad_fallback_to_all(client, setup_db):
    """Test that 'all' bot_type ad is returned as fallback."""
    # Create ad for 'all'
    await client.post(
        "/admin/ads/footer",
        json={
            "bot_type": "all",
            "footer_text": "🌐 Universal Ad",
            "is_active": True,
            "priority": 1,
        },
    )
    
    # Request for converter (no specific ad)
    response = await client.get(
        "/internal/ads/footer",
        params={"bot_type": "converter"},
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Should get 'all' ad as fallback
    assert data["is_active"] is True
    assert "Universal" in data["text"]


@pytest.mark.asyncio
async def test_get_footer_ad_priority(client, setup_db):
    """Test that higher priority ads are returned first."""
    # Create low priority ad
    await client.post(
        "/admin/ads/footer",
        json={
            "bot_type": "compressor",
            "footer_text": "Low Priority Ad",
            "is_active": True,
            "priority": 1,
        },
    )
    
    # Create high priority ad
    await client.post(
        "/admin/ads/footer",
        json={
            "bot_type": "compressor",
            "footer_text": "High Priority Ad",
            "is_active": True,
            "priority": 100,
        },
    )
    
    response = await client.get(
        "/internal/ads/footer",
        params={"bot_type": "compressor"},
    )
    
    assert response.status_code == 200
    data = response.json()
    
    assert "High Priority" in data["text"]


@pytest.mark.asyncio
async def test_get_footer_ad_inactive(client, setup_db):
    """Test that inactive ads are not returned."""
    # Create inactive ad
    await client.post(
        "/admin/ads/footer",
        json={
            "bot_type": "inactive_test",
            "footer_text": "Inactive Ad",
            "is_active": False,
            "priority": 100,
        },
    )
    
    response = await client.get(
        "/internal/ads/footer",
        params={"bot_type": "inactive_test"},
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # Should not return inactive ad
    assert data["is_active"] is False or data["text"] is None


@pytest.mark.asyncio
async def test_get_all_ads(client, setup_db):
    """Test getting all ad configs."""
    # Create multiple ads
    for i in range(3):
        await client.post(
            "/admin/ads/footer",
            json={
                "bot_type": f"bot_{i}",
                "footer_text": f"Ad {i}",
                "is_active": True,
                "priority": i,
            },
        )
    
    response = await client.get("/admin/ads")
    
    assert response.status_code == 200
    data = response.json()
    
    assert len(data) >= 3
    # Should be sorted by priority desc
    priorities = [ad["priority"] for ad in data]
    assert priorities == sorted(priorities, reverse=True)

