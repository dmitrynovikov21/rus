"""
Business logic services for Backend Core.
Separated from transport layer (handlers) following SOLID principles.
"""

import json
from datetime import datetime, timedelta, timezone
from typing import Optional

import redis.asyncio as redis
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from common import get_logger
from common.database import (
    User, 
    Task, 
    ActivityLog, 
    AdConfig, 
    BotType, 
    TaskStatus,
)

logger = get_logger(__name__)

# Redis cache TTL
ADS_CACHE_TTL = 300  # 5 minutes


class UserService:
    """Service for user-related operations."""

    @staticmethod
    async def sync_user(
        session: AsyncSession,
        telegram_id: int,
        username: Optional[str],
        full_name: str,
        language_code: str,
        bot_source: BotType,
    ) -> tuple[User, bool]:
        """
        Sync user data (upsert).
        
        Returns:
            Tuple of (user, is_new)
        """
        # Try to find existing user
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        
        now = datetime.now(timezone.utc)
        
        if user:
            # Update existing user
            user.username = username
            user.full_name = full_name
            user.language_code = language_code
            user.last_active = now
            is_new = False
            
            logger.info(
                "user_updated",
                telegram_id=telegram_id,
                username=username,
            )
        else:
            # Create new user
            user = User(
                telegram_id=telegram_id,
                username=username,
                full_name=full_name,
                language_code=language_code,
                first_bot_seen=bot_source,
                source_bot=bot_source,
                last_active=now,
            )
            session.add(user)
            is_new = True
            
            logger.info(
                "user_created",
                telegram_id=telegram_id,
                username=username,
                bot_source=bot_source.value,
            )
        
        await session.commit()
        await session.refresh(user)
        
        return user, is_new

    @staticmethod
    async def mark_blocked(
        session: AsyncSession,
        telegram_id: int,
    ) -> bool:
        """Mark user as blocked (they blocked the bot)."""
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        
        if user:
            user.is_blocked = True
            await session.commit()
            logger.info("user_marked_blocked", telegram_id=telegram_id)
            return True
        
        return False

    @staticmethod
    async def get_user_by_telegram_id(
        session: AsyncSession,
        telegram_id: int,
    ) -> Optional[User]:
        """Get user by Telegram ID."""
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()


class ActivityService:
    """Service for activity logging."""

    @staticmethod
    async def log_event(
        session: AsyncSession,
        telegram_id: int,
        bot_name: BotType,
        action_type: str,
        action_data: Optional[str] = None,
    ) -> ActivityLog:
        """Log user activity."""
        # Get user ID
        result = await session.execute(
            select(User.id).where(User.telegram_id == telegram_id)
        )
        user_id = result.scalar_one_or_none()
        
        if not user_id:
            raise ValueError(f"User not found: {telegram_id}")
        
        log = ActivityLog(
            user_id=user_id,
            bot_name=bot_name,
            action_type=action_type,
            action_data=action_data,
        )
        session.add(log)
        await session.commit()
        await session.refresh(log)
        
        logger.debug(
            "activity_logged",
            user_id=user_id,
            bot_name=bot_name.value,
            action_type=action_type,
        )
        
        return log


class AdService:
    """Service for ad management with Redis caching."""

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client

    async def get_footer_ad(
        self,
        session: AsyncSession,
        bot_type: str = "all",
    ) -> Optional[str]:
        """
        Get active footer ad for bot type.
        Cached in Redis for 5 minutes.
        """
        cache_key = f"footer_ad:{bot_type}"
        
        # Try cache first
        cached = await self.redis.get(cache_key)
        if cached:
            return cached.decode() if cached != b"__NONE__" else None
        
        # Query database
        result = await session.execute(
            select(AdConfig)
            .where(
                and_(
                    AdConfig.is_active == True,
                    AdConfig.bot_type.in_([bot_type, "all"]),
                )
            )
            .order_by(AdConfig.priority.desc())
            .limit(1)
        )
        ad = result.scalar_one_or_none()
        
        if ad:
            # Cache the result
            await self.redis.setex(cache_key, ADS_CACHE_TTL, ad.footer_text)
            return ad.footer_text
        else:
            # Cache "no ad" to avoid repeated DB queries
            await self.redis.setex(cache_key, ADS_CACHE_TTL, "__NONE__")
            return None

    async def invalidate_cache(self, bot_type: str = "all") -> None:
        """Invalidate ad cache for bot type."""
        # Delete all related cache keys
        for key in ["all", "downloader", "converter", "compressor"]:
            await self.redis.delete(f"footer_ad:{key}")
        
        logger.info("ad_cache_invalidated", bot_type=bot_type)

    @staticmethod
    async def create_ad(
        session: AsyncSession,
        bot_type: str,
        footer_text: str,
        is_active: bool = True,
        priority: int = 0,
    ) -> AdConfig:
        """Create new ad config."""
        ad = AdConfig(
            bot_type=bot_type,
            footer_text=footer_text,
            is_active=is_active,
            priority=priority,
        )
        session.add(ad)
        await session.commit()
        await session.refresh(ad)
        
        logger.info("ad_created", ad_id=ad.id, bot_type=bot_type)
        return ad

    @staticmethod
    async def get_all_ads(session: AsyncSession) -> list[AdConfig]:
        """Get all ad configs."""
        result = await session.execute(
            select(AdConfig).order_by(AdConfig.priority.desc())
        )
        return list(result.scalars().all())


class StatsService:
    """Service for statistics and analytics."""

    @staticmethod
    async def get_summary(session: AsyncSession) -> dict:
        """Get summary statistics."""
        now = datetime.now(timezone.utc)
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)
        
        # Total users
        total_users = await session.scalar(select(func.count(User.id)))
        
        # Active 24h
        active_24h = await session.scalar(
            select(func.count(User.id)).where(User.last_active >= day_ago)
        )
        
        # Active 7d
        active_7d = await session.scalar(
            select(func.count(User.id)).where(User.last_active >= week_ago)
        )
        
        # New today
        new_today = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= day_ago)
        )
        
        # Blocked users
        blocked_users = await session.scalar(
            select(func.count(User.id)).where(User.is_blocked == True)
        )
        
        # Task counts by bot type
        downloads = await session.scalar(
            select(func.count(Task.id)).where(
                and_(
                    Task.bot_type == BotType.DOWNLOADER,
                    Task.status == TaskStatus.COMPLETED,
                )
            )
        )
        
        conversions = await session.scalar(
            select(func.count(Task.id)).where(
                and_(
                    Task.bot_type == BotType.CONVERTER,
                    Task.status == TaskStatus.COMPLETED,
                )
            )
        )
        
        compressions = await session.scalar(
            select(func.count(Task.id)).where(
                and_(
                    Task.bot_type == BotType.COMPRESSOR,
                    Task.status == TaskStatus.COMPLETED,
                )
            )
        )
        
        return {
            "total_users": total_users or 0,
            "active_24h": active_24h or 0,
            "active_7d": active_7d or 0,
            "new_today": new_today or 0,
            "blocked_users": blocked_users or 0,
            "total_downloads": downloads or 0,
            "total_conversions": conversions or 0,
            "total_compressions": compressions or 0,
        }

    @staticmethod
    async def get_segment_counts(session: AsyncSession) -> list[dict]:
        """Get user counts by segment."""
        now = datetime.now(timezone.utc)
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)
        month_ago = now - timedelta(days=30)
        
        segments = []
        
        # New (24h)
        new_count = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= day_ago)
        )
        segments.append({"segment": "new", "count": new_count or 0})
        
        # Active (7d)
        active_count = await session.scalar(
            select(func.count(User.id)).where(
                and_(
                    User.last_active >= week_ago,
                    User.is_blocked == False,
                )
            )
        )
        segments.append({"segment": "active", "count": active_count or 0})
        
        # Sleeping (inactive 30d)
        sleeping_count = await session.scalar(
            select(func.count(User.id)).where(
                and_(
                    User.last_active < month_ago,
                    User.is_blocked == False,
                )
            )
        )
        segments.append({"segment": "sleeping", "count": sleeping_count or 0})
        
        # Dead (blocked)
        dead_count = await session.scalar(
            select(func.count(User.id)).where(User.is_blocked == True)
        )
        segments.append({"segment": "dead", "count": dead_count or 0})
        
        return segments

