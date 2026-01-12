"""
Broadcast Worker - sends mass messages with strict throttling.
CRITICAL: 25 messages/second per bot token to avoid Telegram ban.
"""

import asyncio
from datetime import datetime, timezone
from typing import AsyncIterator, Optional

from aiolimiter import AsyncLimiter
from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.exceptions import (
    TelegramForbiddenError,
    TelegramRetryAfter,
    TelegramBadRequest,
)
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from common import get_logger, get_settings, get_async_session
from common.database import User, Broadcast, BroadcastStatus, UserSegment, BotType

logger = get_logger(__name__)
settings = get_settings()

# Strict rate limit: 25 messages per second
RATE_LIMIT = AsyncLimiter(25, 1)

# Batch size for database fetching (server-side cursor)
BATCH_SIZE = 1000


class BroadcastWorker:
    """
    Worker for sending broadcast messages.
    
    Features:
    - Strict 25 msg/sec throttling
    - Batch fetching (1000 users at a time)
    - Automatic is_blocked handling
    - Progress tracking
    """

    def __init__(self, bot_token: str):
        self.bot = Bot(token=bot_token, parse_mode=ParseMode.HTML)
        self._running = False

    async def start(self) -> None:
        """Start the broadcast worker."""
        self._running = True
        logger.info("broadcaster_started")
        
        while self._running:
            try:
                # Find pending broadcast
                async with get_async_session() as session:
                    broadcast = await self._get_pending_broadcast(session)
                    
                    if broadcast:
                        await self._process_broadcast(session, broadcast)
                    else:
                        # No pending broadcasts, sleep
                        await asyncio.sleep(5)
                        
            except Exception as e:
                logger.error("broadcaster_error", error=str(e))
                await asyncio.sleep(10)

    async def stop(self) -> None:
        """Stop the broadcast worker."""
        self._running = False
        await self.bot.session.close()
        logger.info("broadcaster_stopped")

    async def _get_pending_broadcast(
        self,
        session: AsyncSession,
    ) -> Optional[Broadcast]:
        """Get next pending broadcast."""
        result = await session.execute(
            select(Broadcast)
            .where(Broadcast.status == BroadcastStatus.QUEUED)
            .order_by(Broadcast.created_at)
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _process_broadcast(
        self,
        session: AsyncSession,
        broadcast: Broadcast,
    ) -> None:
        """Process a single broadcast."""
        logger.info(
            "broadcast_starting",
            broadcast_id=broadcast.id,
            segment=broadcast.segment.value,
        )
        
        # Update status to SENDING
        broadcast.status = BroadcastStatus.SENDING
        broadcast.started_at = datetime.now(timezone.utc)
        await session.commit()
        
        sent = 0
        blocked = 0
        failed = 0
        
        try:
            # Build message keyboard if button provided
            keyboard = None
            if broadcast.button_text and broadcast.button_url:
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[[
                        InlineKeyboardButton(
                            text=broadcast.button_text,
                            url=broadcast.button_url,
                        )
                    ]]
                )
            
            # Iterate through users in batches
            async for user in self._get_users(session, broadcast):
                try:
                    # Apply rate limit
                    async with RATE_LIMIT:
                        await self.bot.send_message(
                            chat_id=user.telegram_id,
                            text=broadcast.message_text,
                            reply_markup=keyboard,
                        )
                    
                    sent += 1
                    
                    # Update progress every 100 messages
                    if sent % 100 == 0:
                        broadcast.sent_count = sent
                        broadcast.blocked_count = blocked
                        broadcast.failed_count = failed
                        await session.commit()
                        
                        logger.info(
                            "broadcast_progress",
                            broadcast_id=broadcast.id,
                            sent=sent,
                            blocked=blocked,
                        )
                
                except TelegramForbiddenError:
                    # User blocked the bot
                    blocked += 1
                    await self._mark_user_blocked(session, user.telegram_id)
                    
                except TelegramRetryAfter as e:
                    # Rate limited by Telegram
                    logger.warning("rate_limited", retry_after=e.retry_after)
                    await asyncio.sleep(e.retry_after)
                    
                except TelegramBadRequest as e:
                    # Invalid chat or other error
                    failed += 1
                    logger.warning("send_failed", user_id=user.telegram_id, error=str(e))
                    
                except Exception as e:
                    failed += 1
                    logger.error("send_error", user_id=user.telegram_id, error=str(e))
            
            # Broadcast completed
            broadcast.status = BroadcastStatus.COMPLETED
            broadcast.sent_count = sent
            broadcast.blocked_count = blocked
            broadcast.failed_count = failed
            broadcast.completed_at = datetime.now(timezone.utc)
            await session.commit()
            
            logger.info(
                "broadcast_completed",
                broadcast_id=broadcast.id,
                sent=sent,
                blocked=blocked,
                failed=failed,
            )
            
        except Exception as e:
            # Broadcast failed
            broadcast.status = BroadcastStatus.FAILED
            broadcast.sent_count = sent
            broadcast.blocked_count = blocked
            broadcast.failed_count = failed
            await session.commit()
            
            logger.error(
                "broadcast_failed",
                broadcast_id=broadcast.id,
                error=str(e),
            )

    async def _get_users(
        self,
        session: AsyncSession,
        broadcast: Broadcast,
    ) -> AsyncIterator[User]:
        """
        Get users matching broadcast segment.
        Uses server-side cursor for memory efficiency.
        """
        from datetime import timedelta
        now = datetime.now(timezone.utc)
        
        # Build query based on segment
        query = select(User).where(User.is_blocked == False)
        
        # Apply segment filter
        if broadcast.segment == UserSegment.NEWBIES:
            # Users created in last 24 hours
            query = query.where(User.created_at >= now - timedelta(hours=24))
            
        elif broadcast.segment == UserSegment.ACTIVE_7D:
            # Active in last 7 days
            query = query.where(User.last_active >= now - timedelta(days=7))
            
        elif broadcast.segment == UserSegment.INACTIVE_30D:
            # Inactive for 30+ days
            query = query.where(User.last_active < now - timedelta(days=30))
            
        elif broadcast.segment == UserSegment.POWER_USERS:
            # Users with many tasks (placeholder - needs proper implementation)
            pass
        
        # Apply bot filter if specified
        if broadcast.target_bot:
            query = query.where(User.first_bot_seen == broadcast.target_bot)
        
        # Count total users
        count_query = select(func.count(User.id)).where(
            query.whereclause if query.whereclause is not None else True
        )
        total = await session.scalar(count_query) or 0
        
        broadcast.target_count = total
        await session.commit()
        
        logger.info("broadcast_target_count", count=total)
        
        # Fetch in batches
        offset = 0
        while True:
            result = await session.execute(
                query.order_by(User.id).offset(offset).limit(BATCH_SIZE)
            )
            users = result.scalars().all()
            
            if not users:
                break
            
            for user in users:
                yield user
            
            offset += len(users)

    async def _mark_user_blocked(
        self,
        session: AsyncSession,
        telegram_id: int,
    ) -> None:
        """Mark user as blocked."""
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        
        if user:
            user.is_blocked = True
            await session.commit()
            logger.info("user_marked_blocked", telegram_id=telegram_id)


async def run_broadcaster(bot_token: str) -> None:
    """Run the broadcast worker."""
    worker = BroadcastWorker(bot_token)
    
    try:
        await worker.start()
    except KeyboardInterrupt:
        await worker.stop()

