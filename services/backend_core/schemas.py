"""
Pydantic schemas for Backend Core API.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from common.database import BotType


# === User Sync ===

class UserSyncRequest(BaseModel):
    """Request to sync user data."""
    telegram_id: int
    username: Optional[str] = None
    full_name: str
    language_code: Optional[str] = "en"
    bot_source: BotType = BotType.DOWNLOADER


class UserSyncResponse(BaseModel):
    """Response after user sync."""
    user_id: int
    telegram_id: int
    is_new: bool
    is_blocked: bool


# === Activity Log ===

class LogEventRequest(BaseModel):
    """Request to log user activity."""
    telegram_id: int
    bot_name: BotType
    action_type: str  # download, convert, compress, start, etc.
    action_data: Optional[str] = None  # JSON string with extra data


class LogEventResponse(BaseModel):
    """Response after logging event."""
    success: bool
    log_id: int


# === Ads ===

class FooterAdResponse(BaseModel):
    """Response with footer ad text."""
    text: Optional[str] = None
    is_active: bool = False


class AdConfigCreate(BaseModel):
    """Request to create/update ad config."""
    bot_type: str = "all"  # all, downloader, converter, compressor
    footer_text: str
    is_active: bool = True
    priority: int = 0


class AdConfigResponse(BaseModel):
    """Ad config response."""
    id: int
    bot_type: str
    footer_text: str
    is_active: bool
    priority: int
    created_at: datetime
    updated_at: datetime


# === Stats ===

class StatsSummaryResponse(BaseModel):
    """Summary statistics for admin dashboard."""
    total_users: int
    active_24h: int
    active_7d: int
    new_today: int
    blocked_users: int
    total_downloads: int
    total_conversions: int
    total_compressions: int


class UserSegmentCount(BaseModel):
    """User count by segment."""
    segment: str
    count: int


# === Health ===

class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    database: str
    redis: str

