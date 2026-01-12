"""
FastAPI routes for Backend Core.
Internal API for all bots to sync users, log events, and get ads.
"""

from typing import Optional

import redis.asyncio as redis
from fastapi import APIRouter, Depends, HTTPException, status

from common import get_async_session, get_settings, get_logger
from common.database import BotType

from .schemas import (
    UserSyncRequest,
    UserSyncResponse,
    LogEventRequest,
    LogEventResponse,
    FooterAdResponse,
    AdConfigCreate,
    AdConfigResponse,
    StatsSummaryResponse,
    UserSegmentCount,
    HealthResponse,
)
from .services import UserService, ActivityService, AdService, StatsService

logger = get_logger(__name__)
settings = get_settings()

# Routers
internal_router = APIRouter(prefix="/internal", tags=["internal"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])


# === Dependencies ===

async def get_redis() -> redis.Redis:
    """Get Redis client."""
    client = redis.from_url(str(settings.redis_url))
    try:
        yield client
    finally:
        await client.aclose()


# === Internal API (for bots) ===

@internal_router.post("/sync-user", response_model=UserSyncResponse)
async def sync_user(request: UserSyncRequest):
    """
    Sync user data from bot.
    Called on every /start or important action.
    """
    async with get_async_session() as session:
        user, is_new = await UserService.sync_user(
            session=session,
            telegram_id=request.telegram_id,
            username=request.username,
            full_name=request.full_name,
            language_code=request.language_code or "en",
            bot_source=request.bot_source,
        )
        
        return UserSyncResponse(
            user_id=user.id,
            telegram_id=user.telegram_id,
            is_new=is_new,
            is_blocked=user.is_blocked,
        )


@internal_router.post("/log-event", response_model=LogEventResponse)
async def log_event(request: LogEventRequest):
    """
    Log user activity event.
    Called after important actions (download, convert, etc).
    """
    async with get_async_session() as session:
        try:
            log = await ActivityService.log_event(
                session=session,
                telegram_id=request.telegram_id,
                bot_name=request.bot_name,
                action_type=request.action_type,
                action_data=request.action_data,
            )
            
            return LogEventResponse(success=True, log_id=log.id)
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(e),
            )


@internal_router.get("/ads/footer", response_model=FooterAdResponse)
async def get_footer_ad(
    bot_type: str = "all",
    redis_client: redis.Redis = Depends(get_redis),
):
    """
    Get active footer ad for bot type.
    Cached in Redis for 5 minutes.
    """
    async with get_async_session() as session:
        ad_service = AdService(redis_client)
        text = await ad_service.get_footer_ad(session, bot_type)
        
        return FooterAdResponse(
            text=text,
            is_active=text is not None,
        )


@internal_router.post("/users/mark-blocked")
async def mark_user_blocked(telegram_id: int):
    """
    Mark user as blocked (they blocked the bot).
    Called when bot receives BotBlocked error.
    """
    async with get_async_session() as session:
        success = await UserService.mark_blocked(session, telegram_id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User not found: {telegram_id}",
            )
        
        return {"success": True}


# === Admin API ===

@admin_router.get("/stats/summary", response_model=StatsSummaryResponse)
async def get_stats_summary():
    """Get summary statistics for admin dashboard."""
    async with get_async_session() as session:
        stats = await StatsService.get_summary(session)
        return StatsSummaryResponse(**stats)


@admin_router.get("/stats/segments", response_model=list[UserSegmentCount])
async def get_segment_counts():
    """Get user counts by segment."""
    async with get_async_session() as session:
        segments = await StatsService.get_segment_counts(session)
        return [UserSegmentCount(**s) for s in segments]


@admin_router.post("/ads/footer", response_model=AdConfigResponse)
async def create_ad(
    request: AdConfigCreate,
    redis_client: redis.Redis = Depends(get_redis),
):
    """Create new ad config."""
    async with get_async_session() as session:
        ad = await AdService.create_ad(
            session=session,
            bot_type=request.bot_type,
            footer_text=request.footer_text,
            is_active=request.is_active,
            priority=request.priority,
        )
        
        # Invalidate cache
        ad_service = AdService(redis_client)
        await ad_service.invalidate_cache(request.bot_type)
        
        return AdConfigResponse(
            id=ad.id,
            bot_type=ad.bot_type,
            footer_text=ad.footer_text,
            is_active=ad.is_active,
            priority=ad.priority,
            created_at=ad.created_at,
            updated_at=ad.updated_at,
        )


@admin_router.get("/ads", response_model=list[AdConfigResponse])
async def get_all_ads():
    """Get all ad configs."""
    async with get_async_session() as session:
        ads = await AdService.get_all_ads(session)
        return [
            AdConfigResponse(
                id=ad.id,
                bot_type=ad.bot_type,
                footer_text=ad.footer_text,
                is_active=ad.is_active,
                priority=ad.priority,
                created_at=ad.created_at,
                updated_at=ad.updated_at,
            )
            for ad in ads
        ]


# === Broadcast API ===

from common.database import Broadcast, BroadcastStatus, UserSegment
from pydantic import BaseModel
from typing import Literal


class BroadcastCreate(BaseModel):
    """Request to create a broadcast."""
    text: str
    button_text: str | None = None
    button_url: str | None = None
    target_segment: str = "all"  # new, active, sleeping, all
    target_bot: str | None = None  # downloader, converter, compressor, or None for all


class BroadcastResponse(BaseModel):
    """Broadcast response."""
    id: int
    segment: str
    message_text: str
    status: str
    target_count: int
    sent_count: int
    blocked_count: int
    failed_count: int
    created_at: str


@admin_router.post("/broadcast/create", response_model=BroadcastResponse)
async def create_broadcast(request: BroadcastCreate):
    """Create a new broadcast campaign."""
    # Map string segment to enum
    segment_map = {
        "all": UserSegment.ALL,
        "new": UserSegment.NEWBIES,
        "active": UserSegment.ACTIVE_7D,
        "sleeping": UserSegment.INACTIVE_30D,
    }
    
    segment = segment_map.get(request.target_segment, UserSegment.ALL)
    
    # Map bot type
    bot_type = None
    if request.target_bot:
        bot_map = {
            "downloader": BotType.DOWNLOADER,
            "converter": BotType.CONVERTER,
            "compressor": BotType.COMPRESSOR,
        }
        bot_type = bot_map.get(request.target_bot)
    
    async with get_async_session() as session:
        broadcast = Broadcast(
            segment=segment,
            target_bot=bot_type,
            message_text=request.text,
            button_text=request.button_text,
            button_url=request.button_url,
            status=BroadcastStatus.QUEUED,
        )
        session.add(broadcast)
        await session.commit()
        await session.refresh(broadcast)
        
        logger.info(
            "broadcast_created",
            broadcast_id=broadcast.id,
            segment=segment.value,
        )
        
        return BroadcastResponse(
            id=broadcast.id,
            segment=broadcast.segment.value,
            message_text=broadcast.message_text,
            status=broadcast.status.value,
            target_count=broadcast.target_count,
            sent_count=broadcast.sent_count,
            blocked_count=broadcast.blocked_count,
            failed_count=broadcast.failed_count,
            created_at=broadcast.created_at.isoformat(),
        )


@admin_router.get("/broadcasts", response_model=list[BroadcastResponse])
async def get_broadcasts(limit: int = 20):
    """Get recent broadcasts."""
    from sqlalchemy import select
    
    async with get_async_session() as session:
        result = await session.execute(
            select(Broadcast)
            .order_by(Broadcast.created_at.desc())
            .limit(limit)
        )
        broadcasts = result.scalars().all()
        
        return [
            BroadcastResponse(
                id=b.id,
                segment=b.segment.value,
                message_text=b.message_text,
                status=b.status.value,
                target_count=b.target_count,
                sent_count=b.sent_count,
                blocked_count=b.blocked_count,
                failed_count=b.failed_count,
                created_at=b.created_at.isoformat(),
            )
            for b in broadcasts
        ]


# === Users API (for Admin Panel) ===

from sqlalchemy import select, func
from common.database import User, ActivityLog


class UserResponse(BaseModel):
    """User response for admin panel."""
    id: int
    telegram_id: int
    username: str | None
    full_name: str | None
    first_bot_seen: str | None
    created_at: str
    last_active: str | None
    is_blocked: bool


class UsersListResponse(BaseModel):
    """Users list with pagination."""
    users: list[UserResponse]
    total: int
    page: int
    limit: int


class ActivityLogResponse(BaseModel):
    """Activity log response."""
    id: int
    telegram_id: int
    bot_name: str
    action_type: str
    action_data: str | None
    created_at: str


@admin_router.get("/users", response_model=UsersListResponse)
async def get_users(page: int = 1, limit: int = 20, segment: str | None = None):
    """Get users list with pagination and filters."""
    from datetime import datetime, timedelta
    
    async with get_async_session() as session:
        # Base query
        query = select(User)
        count_query = select(func.count(User.id))
        
        # Filter by segment
        now = datetime.utcnow()
        if segment == "new":
            # New = registered in last 7 days
            query = query.where(User.created_at >= now - timedelta(days=7))
            count_query = count_query.where(User.created_at >= now - timedelta(days=7))
        elif segment == "active":
            # Active = active in last 7 days
            query = query.where(User.last_active >= now - timedelta(days=7))
            count_query = count_query.where(User.last_active >= now - timedelta(days=7))
        elif segment == "sleeping":
            # Sleeping = not active 7-30 days
            query = query.where(
                User.last_active < now - timedelta(days=7),
                User.last_active >= now - timedelta(days=30),
            )
            count_query = count_query.where(
                User.last_active < now - timedelta(days=7),
                User.last_active >= now - timedelta(days=30),
            )
        elif segment == "dead":
            # Dead = not active 30+ days or blocked
            query = query.where(
                (User.last_active < now - timedelta(days=30)) | (User.is_blocked == True)
            )
            count_query = count_query.where(
                (User.last_active < now - timedelta(days=30)) | (User.is_blocked == True)
            )
        
        # Get total count
        total_result = await session.execute(count_query)
        total = total_result.scalar() or 0
        
        # Get users with pagination
        offset = (page - 1) * limit
        query = query.order_by(User.created_at.desc()).offset(offset).limit(limit)
        result = await session.execute(query)
        users = result.scalars().all()
        
        return UsersListResponse(
            users=[
                UserResponse(
                    id=u.id,
                    telegram_id=u.telegram_id,
                    username=u.username,
                    full_name=u.full_name,
                    first_bot_seen=u.first_bot_seen.value if u.first_bot_seen else None,
                    created_at=u.created_at.isoformat(),
                    last_active=u.last_active.isoformat() if u.last_active else None,
                    is_blocked=u.is_blocked,
                )
                for u in users
            ],
            total=total,
            page=page,
            limit=limit,
        )


@admin_router.get("/logs/recent", response_model=list[ActivityLogResponse])
async def get_recent_logs(limit: int = 50):
    """Get recent activity logs."""
    async with get_async_session() as session:
        result = await session.execute(
            select(ActivityLog)
            .order_by(ActivityLog.created_at.desc())
            .limit(limit)
        )
        logs = result.scalars().all()
        
        return [
            ActivityLogResponse(
                id=log.id,
                telegram_id=log.telegram_id,
                bot_name=log.bot_name,
                action_type=log.action_type,
                action_data=log.action_data,
                created_at=log.created_at.isoformat(),
            )
            for log in logs
        ]


# === Health ===

@internal_router.get("/health", response_model=HealthResponse)
async def health_check(redis_client: redis.Redis = Depends(get_redis)):
    """Health check endpoint."""
    db_status = "ok"
    redis_status = "ok"
    
    # Check database
    try:
        async with get_async_session() as session:
            from sqlalchemy import text
            await session.execute(text("SELECT 1"))
    except Exception as e:
        logger.error("db_health_check_failed", error=str(e))
        db_status = "error"
    
    # Check Redis
    try:
        await redis_client.ping()
    except Exception as e:
        logger.error("redis_health_check_failed", error=str(e))
        redis_status = "error"
    
    overall = "healthy" if db_status == "ok" and redis_status == "ok" else "degraded"
    
    return HealthResponse(
        status=overall,
        database=db_status,
        redis=redis_status,
    )

