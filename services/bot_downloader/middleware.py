"""
Middleware for automatic user registration.
Uses LRU cache to minimize database queries.
"""

from functools import lru_cache
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from common.database import User, async_session_maker
from common.logger import logger


class UserRegistrationMiddleware(BaseMiddleware):
    """
    Middleware to automatically register users in the database.
    Uses LRU cache to avoid repeated SELECT queries.
    """
    
    def __init__(self) -> None:
        super().__init__()
        self._registered_users: set[int] = set()
    
    async def __call__(
        self,
        handler: Callable[[Message, dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: dict[str, Any],
    ) -> Any:
        """
        Check if user exists in DB, if not - create.
        """
        if not event.from_user:
            return await handler(event, data)
        
        telegram_id = event.from_user.id
        
        # Check local cache first
        if telegram_id in self._registered_users:
            return await handler(event, data)
        
        # Check database
        async with async_session_maker() as session:
            result = await session.execute(
                select(User).where(User.telegram_id == telegram_id)
            )
            user = result.scalar_one_or_none()
            
            if not user:
                # Create new user
                user = User(
                    telegram_id=telegram_id,
                    username=event.from_user.username,
                    full_name=event.from_user.full_name,
                    language_code=event.from_user.language_code,
                    source_bot="downloader",
                )
                session.add(user)
                await session.commit()
                
                logger.info(
                    "New user registered",
                    telegram_id=telegram_id,
                    username=event.from_user.username,
                )
            
            # Add to local cache
            self._registered_users.add(telegram_id)
        
        return await handler(event, data)

