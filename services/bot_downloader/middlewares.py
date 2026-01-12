"""
Middleware for automatic user registration and management.
Integrates with Backend Core for centralized user tracking.
"""

from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update, User as TelegramUser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from common import User, BotType, get_async_session, get_logger
from services.bot_downloader.core_client import get_core_client

logger = get_logger(__name__)


class UserRegistrationMiddleware(BaseMiddleware):
    """
    Middleware to automatically register users in database.
    Uses LRU cache to minimize database queries.
    """

    def __init__(self) -> None:
        super().__init__()
        self._user_cache: Dict[int, int] = {}  # telegram_id -> db user_id
        self._cache_size = 10000

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        """
        Process incoming update and ensure user exists in database.
        
        Args:
            handler: Next handler in chain
            event: Telegram event object
            data: Event data dictionary
            
        Returns:
            Handler result
        """
        # Extract Telegram user from update
        update: Update = data.get("event_update")
        if not update:
            return await handler(event, data)

        tg_user: TelegramUser | None = None

        if update.message and update.message.from_user:
            tg_user = update.message.from_user
        elif update.callback_query and update.callback_query.from_user:
            tg_user = update.callback_query.from_user

        if not tg_user:
            return await handler(event, data)

        # Check cache first
        if tg_user.id in self._user_cache:
            data["db_user_id"] = self._user_cache[tg_user.id]
            return await handler(event, data)

        # Get or create user in database
        try:
            async with get_async_session() as session:
                db_user = await self._get_or_create_user(session, tg_user)
                data["db_user_id"] = db_user.id

                # Update cache
                self._user_cache[tg_user.id] = db_user.id

                # Limit cache size
                if len(self._user_cache) > self._cache_size:
                    # Remove oldest entries (simple approach)
                    keys_to_remove = list(self._user_cache.keys())[: self._cache_size // 10]
                    for key in keys_to_remove:
                        del self._user_cache[key]

            # Sync with Backend Core (non-blocking)
            try:
                core_client = get_core_client()
                await core_client.sync_user(
                    telegram_id=tg_user.id,
                    username=tg_user.username,
                    full_name=tg_user.full_name or f"User {tg_user.id}",
                    language_code=tg_user.language_code or "en",
                    bot_source="downloader",
                )
            except Exception as e:
                logger.warning("core_sync_failed", error=str(e))

        except Exception as e:
            logger.error(
                "user_registration_failed",
                telegram_id=tg_user.id,
                error=str(e),
            )
            # Continue without user_id in case of error
            pass

        return await handler(event, data)

    async def _get_or_create_user(
        self,
        session: AsyncSession,
        tg_user: TelegramUser,
    ) -> User:
        """
        Get existing user or create new one.
        
        Args:
            session: Database session
            tg_user: Telegram user object
            
        Returns:
            User database model instance
        """
        # Try to find existing user
        result = await session.execute(
            select(User).where(User.telegram_id == tg_user.id)
        )
        user = result.scalar_one_or_none()

        if user:
            # Update user info if changed
            updated = False
            if user.username != tg_user.username:
                user.username = tg_user.username
                updated = True

            full_name = tg_user.full_name or f"User {tg_user.id}"
            if user.full_name != full_name:
                user.full_name = full_name
                updated = True

            if user.language_code != tg_user.language_code:
                user.language_code = tg_user.language_code
                updated = True

            if updated:
                await session.commit()
                logger.info("user_updated", user_id=user.id, telegram_id=tg_user.id)

            return user

        # Create new user
        user = User(
            telegram_id=tg_user.id,
            username=tg_user.username,
            full_name=tg_user.full_name or f"User {tg_user.id}",
            language_code=tg_user.language_code,
            source_bot=BotType.DOWNLOADER,
            is_active=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        logger.info(
            "user_registered",
            user_id=user.id,
            telegram_id=tg_user.id,
            username=tg_user.username,
        )

        return user

